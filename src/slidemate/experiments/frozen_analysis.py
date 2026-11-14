"""Offline reconstruction of frozen, opponent-specific preference estimates."""
import random
import json
from collections import Counter, defaultdict
from .pairing import digest, validate_bundle
from .frozen_judging import reduce_orders
from .stats import percentile, cohen_kappa


def summarize_pairs(pairs, labels, protocol):
    valid = [(p, labels[p['pair_id']]) for p in pairs if labels[p['pair_id']].get('preferred') is not None]
    counts = Counter(r['preferred'] for _, r in valid)
    n = len(valid)
    clusters = defaultdict(list)
    for p, r in valid:
        clusters[p['lecture_id']].append({'a': 1, 'b': 0, 'tie': .5}[r['preferred']])
    ci = None
    reason = 'fewer than two contributing lectures'
    if len(clusters) >= 2:
        rng = random.Random(protocol.get('bootstrap_seed', 20261114))
        keys = sorted(clusters)
        estimates = []
        replicates = protocol.get('bootstrap_replicates', 10000)
        if not isinstance(replicates, int) or replicates < 1:
            raise ValueError('bootstrap_replicates must be positive')
        for _ in range(replicates):
            values = [v for key in rng.choices(keys, k=len(keys)) for v in clusters[key]]
            estimates.append(sum(values) / len(values))
        ci = [percentile(estimates, 2.5), percentile(estimates, 97.5)]
        reason = None
    failures = Counter(labels[p['pair_id']].get('status', 'missing') for p in pairs if labels[p['pair_id']].get('preferred') is None)
    return dict(frozen_n=len(pairs), valid_n=n, W=counts['a'], L=counts['b'], T=counts['tie'],
                win_share=counts['a']/n if n else None, loss_share=counts['b']/n if n else None,
                tie_share=counts['tie']/n if n else None,
                explicit_ties=sum(r.get('tie_source') == 'explicit' for _, r in valid),
                disagreement_ties=sum(r.get('tie_source') == 'order_disagreement' for _, r in valid),
                score=(counts['a']+.5*counts['tie'])/n if n else None,
                decisive_rate=counts['a']/(counts['a']+counts['b']) if counts['a']+counts['b'] else None,
                undefined_reason='no valid pairs' if not n else None,
                decisive_reason='no decisive pairs' if not counts['a']+counts['b'] else None,
                failures=dict(failures), contributing_lectures=len(clusters), ci95=ci, ci_reason=reason,
                excluded_lectures=sorted({p['lecture_id'] for p in pairs}-set(clusters)),
                interval_scope='exploratory; matched valid subset; does not correct selection bias')


def reconstruct(bundle, records, judges):
    validate_bundle(bundle)
    pairs = {p['pair_id']: p for p in bundle['pairs']}
    grouped = defaultdict(list)
    signatures = {}
    for r in records:
        if r['pair_id'] not in pairs or r['judge'] not in judges:
            raise ValueError('unknown pair or judge')
        p = pairs[r['pair_id']]
        signature = (r['model'],r['prompt_hash'],r['retry_attempts'])
        if r['judge'] in signatures and signatures[r['judge']] != signature:
            raise ValueError('mixed execution settings')
        signatures[r['judge']] = signature
        if type(r.get('attempt')) is not int or not 1 <= r['attempt'] <= r['retry_attempts']:
            raise ValueError('attempt outside retry policy')
        if r['order'] not in ('ab','ba'):
            raise ValueError('invalid order')
        payload = {k:p[k] for k in ('concept_id','goal_id','concept','goal','context')}
        payload.update(a=p[r['order'][0]]['content'], b=p[r['order'][1]]['content'])
        if r['request_hash'] != digest(payload):
            raise ValueError('request does not match frozen display')
        expected = {'manifest_hash': bundle['manifest_hash'], 'context_hash': p['context_hash'],
                    'a_hash': p['a']['content_hash'], 'b_hash': p['b']['content_hash']}
        if any(r.get(k) != v for k, v in expected.items()):
            raise ValueError('changed frozen record inputs')
        keys = ('manifest_hash','pair_id','judge','model','order','context_hash','a_hash','b_hash','prompt_hash','request_hash','retry_attempts')
        if r.get('fingerprint') != digest({k:r[k] for k in keys}):
            raise ValueError('record fingerprint mismatch')
        if 'raw_response' in r:
            if r.get('raw_response_hash') != digest(r['raw_response']):
                raise ValueError('raw response mismatch')
            if r.get('status') == 'ok':
                parsed = json.loads(r['raw_response']) if isinstance(r['raw_response'],str) else r['raw_response']
                if parsed.get('preferred') != r.get('raw_choice') or parsed.get('rationale') != r.get('rationale'):
                    raise ValueError('raw response outcome mismatch')
        elif r.get('status') == 'ok':
            raise ValueError('missing raw response')
        grouped[r['judge'], r['pair_id']].append(r)
    labels = {j:{pid: reduce_orders(grouped[j,pid]) for pid in pairs} for j in judges}
    for j in judges:
        for pid in pairs:
            if labels[j][pid]['preferred'] is None:
                rows = grouped[j,pid]
                labels[j][pid]['status'] = 'missing' if not rows else 'failed' if any(r.get('status') == 'failed' and r.get('failure_type') != 'ValueError' for r in rows) else 'invalid'
    reports = {}
    for opponent in sorted({p['opponent'] for p in pairs.values()}):
        subset = [p for p in pairs.values() if p['opponent'] == opponent]
        reports[opponent] = {j:summarize_pairs(subset, labels[j], bundle['protocol']) for j in judges}
    return {'manifest_hash':bundle['manifest_hash'], 'reports':reports, 'labels':labels,
            'inventory_lectures_without_pairs': sorted({s['lecture_id'] for s in bundle['inventory']['strata']} - {p['lecture_id'] for p in pairs.values()})}


def judge_agreement(analysis, primary, secondary):
    a, b = analysis['labels'][primary], analysis['labels'][secondary]
    av = {k for k,v in a.items() if v['preferred'] is not None}
    bv = {k for k,v in b.items() if v['preferred'] is not None}
    shared = sorted(av & bv)
    x, y = [a[k]['preferred'] for k in shared], [b[k]['preferred'] for k in shared]
    return {'primary_n':len(av), 'secondary_n':len(bv), 'shared_n':len(shared), 'pair_ids':shared,
            'agreement':sum(i==j for i,j in zip(x,y))/len(shared) if shared else None,
            'kappa':cohen_kappa(x,y) if shared else None, 'reason':None if shared else 'no shared valid pairs'}


def human_preference(bundle, assignments, labels, fixed_analysis):
    """One preassigned human display order; overlap never replaces primary labels."""
    validate_bundle(bundle)
    if fixed_analysis['manifest_hash'] != bundle['manifest_hash']:
        raise ValueError('judge outputs belong to another freeze')
    pairs = {p['pair_id'] for p in bundle['pairs']}
    indexed = {}
    for row in labels:
        key = row['assignment_id']
        if key in indexed:
            raise ValueError('duplicate human label')
        indexed[key] = row
    result, seen = [], set()
    primaries = {}
    for a in assignments:
        if a['role'] == 'primary':
            if a['pair_id'] in primaries:
                raise ValueError('multiple primary raters for pair')
            primaries[a['pair_id']] = a['rater_id']
    for a in assignments:
        if a['role'] == 'overlap' and primaries.get(a['pair_id']) == a['rater_id']:
            raise ValueError('overlap must be independent')
    for a in assignments:
        aid = a['assignment_id']
        if aid in seen or a['pair_id'] not in pairs or a['manifest_hash'] != bundle['manifest_hash']:
            raise ValueError('invalid human assignment')
        seen.add(aid)
        if a['role'] not in ('primary','overlap') or a['order'] not in ('ab','ba') or not a['rater_id']:
            raise ValueError('invalid human assignment policy')
        raw = indexed.get(aid, {}).get('raw_choice')
        if raw not in (None,'a','b','tie'):
            raise ValueError('invalid human choice')
        canonical = raw if raw in (None,'tie') or a['order']=='ab' else {'a':'b','b':'a'}[raw]
        result.append({**a,'raw_choice':raw,'canonical_vote':canonical,'status':'missing' if raw is None else 'ok'})
    if set(indexed)-seen:
        raise ValueError('unassigned labels')
    return result


def analyze(bundle, records):
    judges = sorted(set(bundle['protocol'].get('judges', [])) | {r['judge'] for r in records})
    result = reconstruct(bundle, records, judges)
    if 'primary' in judges and 'secondary' in judges:
        result['agreement'] = judge_agreement(result,'primary','secondary')
    return result
