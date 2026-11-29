#!/usr/bin/env python3
"""Assemble explicitly attributed local-agent drafts using production validators.

This is not a DeepSeek/API run. Local authors follow the frozen Questioner prompt;
independent reviewers must supply hash-bound Critic judgements before acceptance.
"""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from review_recovery import BASE, PRIOR, OUT, digest, save, write_csv
from recover_single_slidemate import inspect_prior
from slidemate.core.agents import questioner, critic
from slidemate.core.math_checks import check_task
from slidemate.core.types import to_dict


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidates',type=Path,default=OUT/'local_generation')
    ap.add_argument('--round',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--selected',type=Path,help='Optional JSON list of IDs for later rounds')
    ap.add_argument('--output',type=Path,default=OUT)
    args=ap.parse_args();out=args.output
    plan=json.loads((out/'plan_round_1.json').read_text())
    selected=set(json.loads(args.selected.read_text()) if args.selected else plan['selected'])
    original=json.loads((BASE/'items.json').read_text())
    items=json.loads((out/'items.json').read_text()) if args.round>1 else list(original)
    _,policy,_,_,deck,catalog,_,slots,contexts,_=inspect_prior(PRIOR)
    raw={}
    for p in sorted(args.candidates.glob('c*.json')):
        tasks=json.loads(p.read_text())
        if isinstance(tasks,dict):tasks=tasks.get('tasks',[])
        for task in tasks:
            if task['id'] in raw:raise ValueError('Duplicate candidate '+task['id'])
            raw[task['id']]=task
    if selected-set(raw):raise ValueError('Missing candidates: '+str(sorted(selected-set(raw))))
    checks=[];provenance=[]
    old_provenance={}
    if args.round>1:
        import csv
        with (out/'provenance.csv').open(encoding='utf-8-sig') as f:old_provenance={r['ID']:r for r in csv.DictReader(f)}
    retained=json.loads((BASE/'manifest.json').read_text())['retained_item_hashes']
    for i,(old,slot) in enumerate(zip(original,slots),1):
        tid=old['task']['id'];error=None
        if tid in selected:
            data=raw[tid]
            scoped=replace(deck,slides=contexts[slot['concept_id']])
            try:
                task=questioner.parse({'tasks':[data]},catalog.concept(slot['concept_id']),scoped,
                    replace(policy,kinds=(slot['kind'],)),kinds=(slot['kind'],))[0]
                task=replace(task,id=tid)
                math=check_task(task)
                failure=critic.explicit_failure(task)
                if task.bloom!=plan['inherited_bloom_targets'][tid]:
                    error='Declared Bloom differs from inherited target; independent actual-operation review still required.'
                if failure:error=failure
                if not math['passed']:error='; '.join(x['message'] for x in math['failures']) or 'Unverified mathematical claims'
                items[i-1]={'concept_id':slot['concept_id'],'page':task.page,'task':to_dict(task),
                    'verdicts':[],'rounds':args.round-1,'status':'flagged',
                    'error':error or 'Independent Critic review pending',
                    'history':[{'event':'local_agent_draft','provider':'codex-local-agent','round':args.round,
                        'task':to_dict(task),'prompt':'questioner.v8-after-review.txt'},
                        {'event':'programmatic_checks','checks':math}]}
                checks.append({'ID':tid,'schema_ok':True,'programmatic':math,'explicit_failure':failure,
                    'error':error,'task_sha256':digest(to_dict(task))})
            except Exception as exc:
                error=f'{type(exc).__name__}: {exc}'
                items[i-1]={**items[i-1],'status':'invalid','error':error}
                checks.append({'ID':tid,'schema_ok':False,'error':error,'raw_candidate_sha256':digest(data)})
        touched=tid in selected or old_provenance.get(tid,{}).get('version')=='v8-after-review'
        version='v8-after-review' if touched else ('v6' if str(i) in retained else 'v7')
        provenance.append({'ID':tid,'№':i,'version':version,'reason':
            'Substantive defect(s): see defect_register.csv' if touched else 'Unchanged; no substantive defect selected',
            'original_sha256':digest(old),'final_sha256':digest(items[i-1]),'status':items[i-1]['status'],
            'source':str(BASE/'items.json'),'round':args.round if tid in selected else old_provenance.get(tid,{}).get('round',0),
            'generator':'codex-local-agent' if touched else 'original-deepseek-flash',
            'task_sha256':digest(items[i-1]['task'])})
        if not touched and digest(old)!=digest(items[i-1]):raise AssertionError('Retained item mutated: '+tid)
    round_dir=out/f'local_round_{args.round}'
    round_dir.mkdir(exist_ok=True)
    save(round_dir/'candidate_validation.json',checks)
    save(round_dir/'items.json',items);save(out/'items.json',items)
    write_csv(out/'provenance.csv',provenance,list(provenance[0]))
    manifest={**plan,'status':'awaiting_independent_review','provider':'codex-local-agent',
        'inference_method_changed':True,'external_attempts':'generation_round_1/manifest.json',
        'independent_round':args.round,'counts':{s:sum(x['status']==s for x in items) for s in ['ok','flagged','invalid','error']},
        'limitation':'Local development repair, not a controlled DeepSeek acquisition; do not publish as the planned Table 1 run.'}
    save(out/'manifest.json',manifest)
    print(json.dumps({'candidates':len(selected),'schema_failures':sum(not c['schema_ok'] for c in checks),
        'programmatic_failures':sum(c['schema_ok'] and not c['programmatic']['passed'] for c in checks)}))


if __name__=='__main__':main()
