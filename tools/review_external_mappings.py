#!/usr/bin/env python3
"""Validate explicit agent-reviewed goal mappings, preserving unmatched populations.

This produces a review registry, not a replacement for any frozen judging bundle.
Null mappings are first-class; subject-matter approval is never inferred.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from slidemate.experiments.pairing import digest, eligibility, acquisition_reasons


def map_records(candidates, decisions, inventory):
    by_id = {r['candidate_id']:r for r in candidates}
    reviewed = {r['candidate_id']:r for r in decisions}
    if len(by_id)!=len(candidates) or len(reviewed)!=len(decisions) or set(by_id)!=set(reviewed):
        raise ValueError('One decision for every candidate, including unmatched records, required')
    cells = {(c['lecture_id'],c['goal_id']):c for c in inventory['strata']}
    result = []
    for cid,c in by_id.items():
        d = reviewed[cid]
        if c['content_hash']!=digest(c['content']) or d.get('content_hash')!=c['content_hash']:
            raise ValueError('Mapping content hash mismatch')
        status = d.get('mapping_status')
        if status not in ('matched','unmapped_goal','ambiguous_goal') or not d.get('rationale') or not d.get('mapper'):
            raise ValueError('Explicit mapping status, rationale and mapper required')
        goal = d.get('goal_id')
        cell = cells.get((c['lecture_id'],goal))
        if status=='matched':
            if cell is None or any(c[k]!=cell[k] for k in ('revision','language','replicate')):
                raise ValueError('Mapped goal must belong to exact source revision')
        elif goal is not None:
            raise ValueError('Unmatched questions must not acquire invented goal identities')
        issues = eligibility(c['content'])+acquisition_reasons(c['provenance'])
        if status!='matched':issues.append(status)
        result.append({'candidate_id':cid,'system':c['system'],'lecture_id':c['lecture_id'],
            'revision':c['revision'],'content_hash':c['content_hash'],'mapping_status':status,
            'concept_id':cell['concept_id'] if cell else None,'goal_id':goal,
            'mapper':d['mapper'],'reviewer':'not_independently_human_reviewed','rationale':d['rationale'],
            'qualified_human_review':False,'structurally_eligible_and_goal_matched':not issues,
            'exclusion_reasons':issues,'nearest_goals_considered':d.get('nearest_goals_considered',[])})
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidates',type=Path,action='append',required=True)
    p.add_argument('--decisions',type=Path,required=True)
    p.add_argument('--inventory',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():raise SystemExit('Use a new output directory')
    from research_provenance import published_source
    code=published_source(ROOT)
    candidates=[json.loads(line) for path in args.candidates for line in path.read_text().splitlines() if line.strip()]
    decisions=json.loads(args.decisions.read_text())
    inventory=json.loads(args.inventory.read_text())
    mappings=map_records(candidates,decisions,inventory)
    args.output.mkdir(parents=True,mode=0o700)
    (args.output/'mapping-registry.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in mappings))
    coverage=[]
    for system in sorted({c['system'] for c in candidates}):
        for lecture in sorted({c['lecture_id'] for c in inventory['strata']}):
            subset=[m for m in mappings if m['system']==system and m['lecture_id']==lecture]
            coverage.append({'system':system,'lecture_id':lecture,'acquired':len(subset),
                'mapping_status_counts':dict(Counter(m['mapping_status'] for m in subset)),
                'eligible_before_retention_cap':sum(m['structurally_eligible_and_goal_matched'] for m in subset),
                'goal_counts':dict(Counter(m['goal_id'] for m in subset if m['structurally_eligible_and_goal_matched']))})
    status={'status':'agent_review_complete_qualified_human_review_pending','total':len(mappings),
        'counts':dict(Counter(m['mapping_status'] for m in mappings)),
        'eligible_before_retention_cap':sum(m['structurally_eligible_and_goal_matched'] for m in mappings),
        'coverage':coverage,'quality_filtering':False,'frozen_judging_bundle_modified':False,
        'input_sha256':{str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in [*args.candidates,args.decisions,args.inventory]},
        'code_provenance':code}
    (args.output/'mapping-manifest.json').write_text(json.dumps(status,indent=2)+'\n')
    print(json.dumps({k:status[k] for k in ('status','total','counts','eligible_before_retention_cap')}))


if __name__=='__main__':main()
