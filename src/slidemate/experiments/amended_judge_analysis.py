"""Join independently validated judge ledgers after a prospective model amendment.

Raw records retain their original manifest hashes and execution fingerprints.
Only a secondary model identity change is allowed; the frozen population, prompt,
retry limits, and primary model must otherwise be identical.
"""
import copy
from collections import Counter

from .frozen_analysis import analyze, judge_agreement, summarize_pairs
from .pairing import validate_bundle


def analyze_amended_judges(primary_bundle, primary_records, secondary_bundle, secondary_records):
    validate_bundle(primary_bundle)
    validate_bundle(secondary_bundle)
    for key in set(primary_bundle) | set(secondary_bundle):
        if key not in ('manifest_hash','protocol') and primary_bundle.get(key)!=secondary_bundle.get(key):
            raise ValueError('Frozen population differs across judge bundles')
    old=copy.deepcopy(primary_bundle['protocol'])
    new=copy.deepcopy(secondary_bundle['protocol'])
    old_model=old['judges'].pop('secondary',None)
    new_model=new['judges'].pop('secondary',None)
    if old!=new or old_model is None or new_model is None:
        raise ValueError('Only the secondary model identity may be amended')
    records={'primary':list(primary_records),'secondary':list(secondary_records)}
    for role,rows in records.items():
        if any(r.get('judge')!=role for r in rows):
            raise ValueError(f'{role} ledger must contain only its own role')
    sources={'primary':analyze(primary_bundle,records['primary']),
             'secondary':analyze(secondary_bundle,records['secondary'])}
    labels={role:sources[role]['labels'][role] for role in sources}
    pairs=primary_bundle['pairs']
    combined={'labels':labels}
    reports={op:{role:copy.deepcopy(sources[role]['reports'][op][role]) for role in sources}
             for op in sources['primary']['reports']}
    by_opponent={}
    by_lecture={}
    for opponent in reports:
        selected=[p for p in pairs if p['opponent']==opponent]
        ids={p['pair_id'] for p in selected}
        subset={'labels':{role:{pid:row for pid,row in values.items() if pid in ids}
                          for role,values in labels.items()}}
        by_opponent[opponent]=judge_agreement(subset,'primary','secondary')
        by_lecture[opponent]={lecture:{role:summarize_pairs([p for p in selected if p['lecture_id']==lecture],labels[role],primary_bundle['protocol'])
                                     for role in sources}
                               for lecture in sorted({s['lecture_id'] for s in primary_bundle['inventory']['strata']})}
    coverage={}
    for role,rows in records.items():
        attempted={(r['pair_id'],r['order']) for r in rows}
        coverage[role]={'planned_orders':len(pairs)*2,'attempted_orders':len(attempted),
                        'orders_without_saved_terminal_record':len(pairs)*2-len(attempted),
                        'valid_aggregated_pairs':sum(r.get('preferred') is not None for r in labels[role].values()),
                        'record_status_counts':dict(Counter(r['status'] for r in rows))}
    return {'schema_version':'slidemate.preference_analysis.amended_secondary.v1',
            'source_manifest_hashes':{'primary':primary_bundle['manifest_hash'],'secondary':secondary_bundle['manifest_hash']},
            'models':{'primary':primary_bundle['protocol']['judges']['primary'],'secondary':new_model},
            'model_identity_scope':'requested aliases; per-call returned names do not establish immutable backend versions',
            'superseded_secondary_model':old_model,'records_rewritten':False,
            'same_frozen_population_verified':True,'reports':reports,'per_lecture':by_lecture,
            'labels':labels,'agreement':{**judge_agreement(combined,'primary','secondary'),'scope':'pooled diagnostic only'},
            'agreement_by_opponent':by_opponent,'coverage':coverage,
            'generation_comparability':copy.deepcopy(primary_bundle['generation_comparability']),
            'source_records':copy.deepcopy(records)}
