"""Independent, append-only frozen pair/order execution (no unrelated metrics)."""
import json
import hashlib
from pathlib import Path
from slidemate.experiments.pairing import digest, validate_bundle

PROMPT = Path(__file__).parents[1] / 'core/prompts/judge-pairwise.v3.txt'


def reduce_orders(records):
    """Reduce terminal attempts; reject conflicting duplicates and invalid vote claims."""
    terminal = {}
    seen = {}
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
    return True


def execute(bundle, judges, path, call):
    """call(model, prompt, payload) returns JSON text/dict in a fresh context.

    judges maps stable judge names to model identities. Every attempt is flushed before
    advancing. Existing records must exactly match the frozen execution fingerprint.
    """
    validate_bundle(bundle)
    prompt = PROMPT.read_text(encoding='utf-8')
    if judges != bundle['protocol']['judges']:
        raise ValueError('judges differ from frozen contract')
    if hashlib.sha256(prompt.encode()).hexdigest() != bundle['protocol']['prompt_hash']:
        raise ValueError('prompt differs from frozen contract')
    attempts = bundle['protocol']['retry_attempts']
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    expected = {}
    for p in bundle['pairs']:
        for judge, model in judges.items():
            for order in ('ab','ba'):
                meta,payload = _expected(bundle,p,judge,order)
                expected[(p['pair_id'],judge,order)] = (meta,payload)
    groups = {}
    for r in rows:
        validate_record(bundle,r)
        key = (r['pair_id'],r['judge'],r['order'])
        group = groups.setdefault(key, [])
        same = [x for x in group if x['attempt'] == r['attempt']]
        if same and same[0] != r:
            raise ValueError('conflicting duplicate attempt')
        if not same:
            group.append(r)
    for group in groups.values():
        reduce_orders(group)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as stream:
        for key,(meta,payload) in expected.items():
            prior = sorted(groups.get(key, []), key=lambda r:r['attempt'])
            if [r['attempt'] for r in prior] != list(range(1,len(prior)+1)) or any(r['status']=='ok' for r in prior[:-1]):
                raise ValueError('illegal retry history')
            if prior and prior[-1]['status'] == 'ok':
                reduce_orders(prior)
                continue
            for attempt in range(len(prior)+1,attempts+1):
                row = dict(meta, attempt=attempt, status='failed', failure_type=None, raw_choice=None, canonical_vote=None, rationale=None, acquisition='fresh' if attempt==1 else 'retry', display_to_canonical={'a':key[2][0],'b':key[2][1]})
                try:
                    raw = call(meta['model'],prompt,json.loads(json.dumps(payload)))
                except Exception as exc:
                    row.update(failure_type='provider_error', error=str(exc))
                else:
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
                stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
                stream.flush()
                rows.append(row)
                if row['status']=='ok':
                    break
    return rows
