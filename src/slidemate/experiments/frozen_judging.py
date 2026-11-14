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
    if len(terminal) != 2 or any(r.get('status') != 'ok' for r in terminal.values()):
        return {'preferred': None, 'tie_source': None, 'status': 'invalid'}
    a, b = [terminal[o]['canonical_vote'] for o in ('ab','ba')]
    return {'preferred': a if a == b else 'tie', 'tie_source': ('explicit' if a == b == 'tie' else 'order_disagreement' if a != b else None), 'status': 'ok'}


def execute(bundle, judges, path, call):
    """call(model, prompt, payload) returns JSON text/dict in a fresh context.

    judges maps stable judge names to model identities. Every attempt is flushed before
    advancing. Existing records must exactly match the frozen execution fingerprint.
    """
    validate_bundle(bundle)
    prompt = PROMPT.read_text(encoding='utf-8')
    attempts = bundle['protocol'].get('retry_attempts', 2)
    if type(attempts) is not int or not 1 <= attempts <= 10:
        raise ValueError('retry_attempts must be between 1 and 10')
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    expected = {}
    for p in bundle['pairs']:
        for judge, model in judges.items():
            for order in ('ab','ba'):
                payload = {k:p[k] for k in ('concept_id','goal_id','concept','goal','context')}
                payload.update(a=p[order[0]]['content'], b=p[order[1]]['content'])
                meta = dict(manifest_hash=bundle['manifest_hash'], pair_id=p['pair_id'], judge=judge, model=model, order=order,
                            context_hash=p['context_hash'], a_hash=p['a']['content_hash'], b_hash=p['b']['content_hash'],
                            prompt_hash=hashlib.sha256(prompt.encode()).hexdigest(), request_hash=digest(payload), retry_attempts=attempts)
                meta['fingerprint'] = digest(meta)
                expected[(p['pair_id'],judge,order)] = (meta,payload)
    groups = {}
    for r in rows:
        key = (r['pair_id'],r['judge'],r['order'])
        if key not in expected or any(r.get(k) != v for k,v in expected[key][0].items()):
            raise ValueError('incompatible resume fingerprint')
        if type(r.get('attempt')) is not int or not 1 <= r['attempt'] <= attempts:
            raise ValueError('invalid attempt')
        if 'raw_response' in r:
            if digest(r['raw_response']) != r.get('raw_response_hash'):
                raise ValueError('raw response hash mismatch')
            if r.get('status') == 'ok':
                parsed = json.loads(r['raw_response']) if isinstance(r['raw_response'],str) else r['raw_response']
                if parsed.get('preferred') != r.get('raw_choice') or parsed.get('rationale') != r.get('rationale'):
                    raise ValueError('raw response outcome mismatch')
        elif r.get('status') == 'ok':
            raise ValueError('missing raw response')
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
                    row['raw_response'] = raw
                    row['raw_response_hash'] = digest(raw)
                    result = json.loads(raw) if isinstance(raw,str) else raw
                    choice = result.get('preferred')
                    if choice not in ('a','b','tie') or not isinstance(result.get('rationale'),str):
                        raise ValueError('invalid response')
                    row.update(status='ok', raw_choice=choice, canonical_vote=choice if choice=='tie' else row['display_to_canonical'][choice], rationale=result['rationale'])
                except Exception as exc:
                    row['failure_type'] = type(exc).__name__
                    row['error'] = str(exc)
                stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
                stream.flush()
                rows.append(row)
                if row['status']=='ok':
                    break
    return rows
