"""Offline reconstruction of frozen, opponent-specific preference estimates."""
import random
import copy
from collections import Counter, defaultdict
from .pairing import digest, validate_bundle
from .frozen_judging import reduce_orders, validate_record, validate_execution_settings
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


def reconstruct(bundle, records, judges=None):
    validate_bundle(bundle)
    declared = bundle['protocol']['judges']
    if judges is not None and set(judges) != set(declared):
        raise ValueError('analysis must include all declared judges')
    judges = sorted(declared)
    records = copy.deepcopy(list(records))
    validate_execution_settings(records)
    pairs = {p['pair_id']: p for p in bundle['pairs']}
    grouped = defaultdict(list)
    for record in records:
        validate_record(bundle, record)
        grouped[record['judge'], record['pair_id']].append(record)
    labels = {j:{pid: reduce_orders(grouped[j,pid]) for pid in pairs} for j in judges}
    opponents = sorted((set(bundle['protocol'].get('systems', [])) |
                        {r['system'] for r in bundle['coverage']} |
                        {p['opponent'] for p in pairs.values()}) - {'slidemate'})
    reports = {op:{j:summarize_pairs([p for p in pairs.values() if p['opponent']==op], labels[j], bundle['protocol'])
                   for j in judges} for op in opponents}
    return {'manifest_hash':bundle['manifest_hash'], 'reports':reports, 'labels':labels,
            'records':records, 'generation_comparability':copy.deepcopy(bundle['generation_comparability']),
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
    _validate_fixed(bundle, fixed_analysis)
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
        provided = indexed.get(aid, {})
        if any(k in provided and provided[k] != a[k] for k in ('pair_id','manifest_hash','rater_id','order')):
            raise ValueError('human label assignment linkage mismatch')
        if 'canonical_vote' in provided and provided['canonical_vote'] != canonical:
            raise ValueError('human canonical vote mismatch')
        result.append({**a,'raw_choice':raw,'canonical_vote':canonical,'status':'missing' if raw is None else 'ok'})
    if set(indexed)-seen:
        raise ValueError('unassigned labels')
    return result


def _validate_fixed(bundle, fixed_analysis):
    if not isinstance(fixed_analysis,dict) or 'records' not in fixed_analysis:
        raise ValueError('fixed saved judge records required')
    rebuilt = analyze(bundle, fixed_analysis['records'])
    if rebuilt != fixed_analysis:
        raise ValueError('fixed judge analysis does not reconstruct')
    return rebuilt


def human_agreement(bundle, assignments, labels, fixed_analysis):
    """Descriptive primary-human comparisons; overlap never fills missing primary."""
    humans = human_preference(bundle, assignments, labels, fixed_analysis)
    primary = {h['pair_id']:h for h in humans if h['role']=='primary'}
    output = {}
    for opponent in fixed_analysis['reports']:
        ids = {p['pair_id'] for p in bundle['pairs'] if p['opponent']==opponent}
        sampled = sorted(ids & set(primary))
        hv = {pid for pid in sampled if primary[pid]['canonical_vote'] is not None}
        output[opponent] = {}
        for judge in bundle['protocol']['judges']:
            outcomes = fixed_analysis['labels'][judge]
            jv = {pid for pid in sampled if outcomes[pid]['preferred'] is not None}
            shared = sorted(hv & jv)
            x = [outcomes[pid]['preferred'] for pid in shared]
            y = [primary[pid]['canonical_vote'] for pid in shared]
            output[opponent][judge] = dict(frozen_n=len(ids), sampled_n=len(sampled),
                unassigned_n=len(ids)-len(sampled), human_valid_n=len(hv), human_missing_n=len(sampled)-len(hv),
                judge_valid_n=len(jv), judge_unresolved_n=len(sampled)-len(jv), shared_n=len(shared), pair_ids=shared,
                agreement=sum(a==b for a,b in zip(x,y))/len(shared) if shared else None,
                kappa=cohen_kappa(x,y) if shared else None,
                reason=None if shared else 'no shared valid primary-human and judge pairs')
    return {'manifest_hash':bundle['manifest_hash'], 'reports':output, 'human_records':humans,
            'overlap_n':sum(h['role']=='overlap' for h in humans)}


def analyze(bundle, records):
    result = reconstruct(bundle, records)
    judges = bundle['protocol']['judges']
    if 'primary' in judges and 'secondary' in judges:
        result['agreement'] = {**judge_agreement(result,'primary','secondary'),
                               'scope':'pooled diagnostic only; not a headline preference score'}
        result['agreement_by_opponent'] = {}
        for op in result['reports']:
            ids = {p['pair_id'] for p in bundle['pairs'] if p['opponent']==op}
            subset = {'labels':{j:{pid:r for pid,r in rows.items() if pid in ids}
                                for j,rows in result['labels'].items()}}
            result['agreement_by_opponent'][op] = judge_agreement(subset,'primary','secondary')
    return result
