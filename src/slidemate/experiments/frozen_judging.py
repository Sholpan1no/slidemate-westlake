"""Independent, append-only frozen pair/order execution (no unrelated metrics)."""
import json
import hashlib
import os
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from slidemate.experiments.pairing import digest, validate_bundle

PROMPT = Path(__file__).parents[1] / 'core/prompts/judge-pairwise.v3.txt'


@dataclass(frozen=True)
class FrozenJudgeResponse:
    """Production response text plus non-secret transport evidence; callbacks may still return JSON."""
    raw_response: object
    metadata: dict


def _validate_settings_fields(record):
    fields = ('execution_settings', 'execution_settings_hash', 'execution_fingerprint')
    if not any(k in record for k in fields):
        return False
    if not all(k in record for k in fields) or not isinstance(record['execution_settings'], dict):
        raise ValueError('incomplete production execution settings')
    if digest(record['execution_settings']) != record['execution_settings_hash']:
        raise ValueError('production execution settings hash mismatch')
    expected = digest({'fingerprint': record['fingerprint'],
                       'execution_settings_hash': record['execution_settings_hash']})
    if expected != record['execution_fingerprint']:
        raise ValueError('production execution fingerprint mismatch')
    return True


def validate_execution_settings(records):
    """One effective configuration per judge, including when reconstructing multiple pairs offline."""
    settings = {}
    for record in records:
        production = _validate_settings_fields(record)
        value = record['execution_settings_hash'] if production else None
        judge = record.get('judge')
        if judge in settings and settings[judge] != value:
            raise ValueError('mixed execution settings for one judge')
        settings[judge] = value


def reduce_orders(records):
    """Reduce terminal attempts; reject conflicting duplicates and invalid vote claims."""
    records = list(records)
    terminal = {}
    seen = {}
    validate_execution_settings(records)
    for r in records:
        key = (r['order'], r.get('attempt', 1))
        if key in seen and seen[key] != r:
            raise ValueError('conflicting duplicate order attempt')
        seen[key] = r
        if r['order'] not in ('ab', 'ba'):
            raise ValueError('invalid order')
        if r.get('status') == 'ok':
            raw = r.get('raw_choice')
            expected = raw if r['order'] == 'ab' or raw == 'tie' else {'a':'b','b':'a'}.get(raw)
            if raw not in ('a','b','tie') or r.get('canonical_vote') != expected:
                raise ValueError('invalid canonical vote')
        if r['order'] not in terminal or r.get('attempt', 1) > terminal[r['order']].get('attempt', 1):
            terminal[r['order']] = r
    for order in terminal:
        history = sorted([r for (o, _), r in seen.items() if o == order], key=lambda r:r.get('attempt',1))
        if [r.get('attempt',1) for r in history] != list(range(1,len(history)+1)) or any(r.get('status') == 'ok' for r in history[:-1]):
            raise ValueError('illegal retry history')
        if any('execution_settings' in r and (r.get('ambiguous') or not r.get('retryable')) for r in history[:-1]):
            raise ValueError('retry after terminal or ambiguous production failure')
    if len(terminal) != 2:
        return {'preferred': None, 'tie_source': None, 'status': 'missing'}
    unresolved = [r for r in terminal.values() if r.get('status') != 'ok']
    if unresolved:
        status = 'failed' if any(r.get('failure_type') != 'response_invalid' for r in unresolved) else 'invalid'
        return {'preferred': None, 'tie_source': None, 'status': status}
    a, b = [terminal[o]['canonical_vote'] for o in ('ab','ba')]
    return {'preferred': a if a == b else 'tie', 'tie_source': ('explicit' if a == b == 'tie' else 'order_disagreement' if a != b else None), 'status': 'ok'}


def _expected(bundle, pair, judge, order):
    payload = {k:pair[k] for k in ('concept_id','goal_id','concept','goal','context')}
    payload.update(a=pair[order[0]]['content'], b=pair[order[1]]['content'])
    meta = dict(manifest_hash=bundle['manifest_hash'], pair_id=pair['pair_id'], judge=judge,
                model=bundle['protocol']['judges'][judge], order=order, context_hash=pair['context_hash'],
                a_hash=pair['a']['content_hash'], b_hash=pair['b']['content_hash'],
                prompt_hash=bundle['protocol']['prompt_hash'], request_hash=digest(payload),
                retry_attempts=bundle['protocol']['retry_attempts'])
    meta['fingerprint'] = digest(meta)
    return meta, payload


def validate_record(bundle, record):
    """Validate persisted execution against its frozen contract, not record assertions."""
    r = record
    pairs = {p['pair_id']:p for p in bundle['pairs']}
    if r.get('pair_id') not in pairs or r.get('judge') not in bundle['protocol']['judges'] or r.get('order') not in ('ab','ba'):
        raise ValueError('unknown pair, judge or order')
    meta, _ = _expected(bundle,pairs[r['pair_id']],r['judge'],r['order'])
    if any(r.get(k) != v for k,v in meta.items()):
        raise ValueError('incompatible frozen execution fingerprint')
    if type(r.get('attempt')) is not int or not 1 <= r['attempt'] <= meta['retry_attempts']:
        raise ValueError('invalid attempt')
    if r.get('display_to_canonical') != {'a':r['order'][0], 'b':r['order'][1]}:
        raise ValueError('display mapping mismatch')
    if r.get('status') not in ('ok','failed'):
        raise ValueError('invalid record status')
    if 'raw_response' in r and digest(r['raw_response']) != r.get('raw_response_hash'):
        raise ValueError('raw response hash mismatch')
    if r['status'] == 'ok':
        if 'raw_response' not in r or r.get('failure_type') is not None:
            raise ValueError('invalid successful response')
        parsed = json.loads(r['raw_response']) if isinstance(r['raw_response'],str) else r['raw_response']
        if not isinstance(parsed,dict) or parsed.get('preferred') not in ('a','b','tie') or not isinstance(parsed.get('rationale'),str):
            raise ValueError('invalid response')
        if parsed['preferred'] != r.get('raw_choice') or parsed['rationale'] != r.get('rationale'):
            raise ValueError('raw response outcome mismatch')
        choice = parsed['preferred']
        expected_vote = choice if choice=='tie' else r['display_to_canonical'][choice]
        if r.get('canonical_vote') != expected_vote:
            raise ValueError('canonical vote mismatch')
    elif r.get('failure_type') not in ('response_invalid','provider_error') or any(r.get(k) is not None for k in ('raw_choice','canonical_vote','rationale')):
        raise ValueError('invalid failed response')
    if _validate_settings_fields(r):
        if type(r.get('retryable')) is not bool or type(r.get('ambiguous')) is not bool:
            raise ValueError('missing production retry disposition')
        if r['status'] == 'ok' and (r['retryable'] or r['ambiguous']):
            raise ValueError('successful production response is terminal')
        if not isinstance(r.get('provider_metadata'), dict) or digest(r['provider_metadata']) != r.get('provider_metadata_hash'):
            raise ValueError('provider metadata hash mismatch')
    return True


def _read_lines(path):
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding='utf-8')
        if text and not text.endswith('\n'):
            raise ValueError('execution ledger has no terminal newline')
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    except (ValueError, UnicodeError):
        raise ValueError('incomplete or invalid execution ledger; reconcile it before resuming') from None


def _append(stream, row):
    stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n')
    stream.flush()
    os.fsync(stream.fileno())


@contextmanager
def _production_lock(path):
    # Kernel-released locks prevent two commands from acquiring the same unfinished order.
    import fcntl
    with Path(str(path) + '.lock').open('a', encoding='utf-8') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('production execution ledger is already in use') from None
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _check_journal(path, rows, expected, settings):
    """A durable start without a terminal order is ambiguous, including after a process crash."""
    starts, finishes = {}, {}
    for entry in _read_lines(path):
        key = (entry.get('pair_id'), entry.get('judge'), entry.get('order'))
        if key not in expected:
            raise ValueError('attempt journal does not match frozen inputs')
        meta, _ = expected[key]
        if any(entry.get(k) != v for k, v in meta.items()) or not _validate_settings_fields(entry):
            raise ValueError('incompatible attempt journal fingerprint')
        if entry['judge'] in settings and entry['execution_settings'] != settings[entry['judge']]:
            raise ValueError('attempt journal execution settings changed')
        attempt = entry.get('attempt')
        if type(attempt) is not int or not 1 <= attempt <= meta['retry_attempts']:
            raise ValueError('invalid journal attempt')
        attempt_key = (*key, attempt)
        if entry.get('event') == 'started':
            if attempt_key in starts or attempt_key in finishes:
                raise ValueError('duplicate or unordered attempt start')
            starts[attempt_key] = entry
        elif entry.get('event') == 'finished':
            if attempt_key not in starts or attempt_key in finishes:
                raise ValueError('missing start or duplicate attempt finish')
            if entry['execution_fingerprint'] != starts[attempt_key]['execution_fingerprint']:
                raise ValueError('journal settings changed within attempt')
            finishes[attempt_key] = entry
        else:
            raise ValueError('unknown attempt journal event')
    terminal = {}
    for row in rows:
        if 'execution_settings' not in row:
            continue
        key = (row['pair_id'], row['judge'], row['order'], row['attempt'])
        if key not in starts or row['execution_fingerprint'] != starts[key]['execution_fingerprint']:
            raise ValueError('production record lacks matching durable start')
        terminal[key] = row
    if set(starts) - set(terminal):
        raise ValueError('unfinished production attempt is ambiguous; manual reconciliation required before resume')
    for key, entry in finishes.items():
        if key not in terminal or entry.get('record_hash') != digest(terminal[key]):
            raise ValueError('attempt finish does not match terminal order record')


def execute(bundle, judges, path, call, *, selected_judges=None, max_new_orders=None, stop_after_failures=None):
    """call(model, prompt, payload) returns JSON text/dict in a fresh context.

    judges maps stable judge names to model identities. Production adapters additionally
    expose execution_settings(judge) and call_judge(judge, model, prompt, payload).
    Their starts are durable before inference; ambiguous attempts are never auto-replayed.
    """
    if max_new_orders is not None and (type(max_new_orders) is not int or max_new_orders < 1):
        raise ValueError('max_new_orders must be a positive integer')
    if stop_after_failures is not None and (type(stop_after_failures) is not int or stop_after_failures < 1):
        raise ValueError('stop_after_failures must be a positive integer')
    validate_bundle(bundle)
    prompt = PROMPT.read_text(encoding='utf-8')
    if judges != bundle['protocol']['judges']:
        raise ValueError('judges differ from frozen contract')
    if hashlib.sha256(prompt.encode()).hexdigest() != bundle['protocol']['prompt_hash']:
        raise ValueError('prompt differs from frozen contract')
    selected = list(judges) if selected_judges is None else list(selected_judges)
    if not selected or len(selected) != len(set(selected)) or set(selected) - set(judges):
        raise ValueError('selected judges must be a non-empty subset of the frozen judges')
    production = hasattr(call, 'execution_settings')
    if production and not hasattr(call, 'call_judge'):
        raise ValueError('production adapter lacks call_judge')
    settings = {judge: json.loads(json.dumps(call.execution_settings(judge))) for judge in selected} if production else {}
    if any(not isinstance(value, dict) for value in settings.values()):
        raise ValueError('production execution settings must be objects')
    attempts = bundle['protocol']['retry_attempts']
    path = Path(path)
    expected = {}
    for p in bundle['pairs']:
        for judge, model in judges.items():
            for order in ('ab','ba'):
                meta,payload = _expected(bundle,p,judge,order)
                expected[(p['pair_id'],judge,order)] = (meta,payload)
    if production and hasattr(call, 'validate_payload'):
        for (_, judge, _), (_, payload) in expected.items():
            if judge in selected:
                call.validate_payload(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _production_lock(path) if production else nullcontext():
        if production and hasattr(call, 'validate_recording'):
            call.validate_recording()
        rows = _read_lines(path)
        groups = {}
        for r in rows:
            validate_record(bundle,r)
            if r['judge'] in selected:
                if production != ('execution_settings' in r):
                    raise ValueError('cannot mix callback and production execution for a judge')
                if production and r['execution_settings'] != settings[r['judge']]:
                    raise ValueError('production execution settings changed; use a new reviewed execution path')
            key = (r['pair_id'],r['judge'],r['order'])
            group = groups.setdefault(key, [])
            same = [x for x in group if x['attempt'] == r['attempt']]
            if same and same[0] != r:
                raise ValueError('conflicting duplicate attempt')
            if not same:
                group.append(r)
        validate_execution_settings(rows)
        for group in groups.values():
            reduce_orders(group)
        journal_path = Path(str(path) + '.attempts.jsonl')
        if production:
            _check_journal(journal_path, rows, expected, settings)
        with path.open('a', encoding='utf-8') as stream, (journal_path.open('a', encoding='utf-8') if production else nullcontext()) as journal:
            return _execute_orders(expected, groups, rows, selected, settings, production, attempts, call, prompt, stream, journal, max_new_orders, stop_after_failures)


def _execute_orders(expected, groups, rows, selected, settings, production, attempts, call, prompt, stream, journal, max_new_orders=None, stop_after_failures=None):
    new_orders = 0
    consecutive_failures = 0
    for key,(meta,payload) in expected.items():
        if key[1] not in selected:
            continue
        prior = sorted(groups.get(key, []), key=lambda r:r['attempt'])
        if [r['attempt'] for r in prior] != list(range(1,len(prior)+1)) or any(r['status']=='ok' for r in prior[:-1]):
            raise ValueError('illegal retry history')
        if prior and prior[-1]['status'] == 'ok':
            reduce_orders(prior)
            continue
        if production and prior and (prior[-1]['ambiguous'] or not prior[-1]['retryable']):
            continue
        for attempt in range(len(prior)+1,attempts+1):
            if max_new_orders is not None and new_orders >= max_new_orders:
                return rows
            row = dict(meta, attempt=attempt, status='failed', failure_type=None, raw_choice=None, canonical_vote=None, rationale=None, acquisition='fresh' if attempt==1 else 'retry', display_to_canonical={'a':key[2][0],'b':key[2][1]})
            if production:
                setting_hash = digest(settings[key[1]])
                row.update(execution_settings=settings[key[1]], execution_settings_hash=setting_hash,
                           execution_fingerprint=digest({'fingerprint': meta['fingerprint'], 'execution_settings_hash': setting_hash}),
                           retryable=False, ambiguous=False)
                lifecycle = {k: row[k] for k in (*meta, 'attempt', 'execution_settings', 'execution_settings_hash', 'execution_fingerprint')}
                _append(journal, {**lifecycle, 'event': 'started', 'ts': datetime.now(timezone.utc).isoformat()})
                if hasattr(call, 'set_attempt_context'):
                    call.set_attempt_context({'pair_id': key[0], 'judge': key[1], 'order': key[2], 'attempt': attempt})
            try:
                arguments = (meta['model'], prompt, json.loads(json.dumps(payload)))
                raw = call.call_judge(key[1], *arguments) if production else call(*arguments)
            except Exception as exc:
                row.update(failure_type='provider_error', error='production provider request failed' if production else str(exc))
                if production:
                    row.update(provider_metadata=getattr(exc, 'metadata', {'error_kind': type(exc).__name__, 'raw_provider_response': None}),
                               ambiguous=getattr(exc, 'ambiguous', True) is not False,
                               retryable=getattr(exc, 'retryable', False) is True)
            else:
                if isinstance(raw, FrozenJudgeResponse):
                    row['provider_metadata'] = raw.metadata
                    raw = raw.raw_response
                elif production:
                    row['provider_metadata'] = {'error_kind': 'adapter_contract', 'raw_provider_response': None}
                try:
                    # Store only JSON-compatible raw material; invalid adapters cannot break persistence.
                    json.dumps(raw)
                    row['raw_response'] = raw
                    row['raw_response_hash'] = digest(raw)
                    result = json.loads(raw) if isinstance(raw,str) else raw
                    if not isinstance(result,dict) or result.get('preferred') not in ('a','b','tie') or not isinstance(result.get('rationale'),str):
                        raise ValueError('invalid response')
                    choice = result['preferred']
                    row.update(status='ok', raw_choice=choice, canonical_vote=choice if choice=='tie' else row['display_to_canonical'][choice], rationale=result['rationale'])
                except Exception as exc:
                    row.update(failure_type='response_invalid', error=str(exc))
                    if production:
                        row.update(retryable=True, ambiguous=False)
            if production:
                row['provider_metadata_hash'] = digest(row['provider_metadata'])
            _append(stream, row)
            new_orders += 1
            rows.append(row)
            if production:
                _append(journal, {**lifecycle, 'event': 'finished', 'record_hash': digest(row),
                                  'ts': datetime.now(timezone.utc).isoformat()})
            consecutive_failures = consecutive_failures + 1 if row['status'] != 'ok' else 0
            if stop_after_failures is not None and consecutive_failures >= stop_after_failures:
                return rows
            if row['status']=='ok' or production and (row['ambiguous'] or not row['retryable']):
                break
    return rows
