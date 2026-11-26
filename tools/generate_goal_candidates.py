#!/usr/bin/env python3
"""Historical goal-conditioned generation for the earlier five-lecture design.

Dry-run is offline. Live mode requires an explicit ExperimentConfig provider and writes
append-only candidates/calls plus a coverage manifest after each goal/system unit.
Auto-Slides and NotebookLM are intentionally not generated here; their acquisition
provenance must be supplied as external archives before they enter the frozen bundle.
That archived design's Auto-Slides inclusion is superseded for current comparisons by
docs/research/baseline-scope-2026-11-25.md; this tool does not implement the new 20×5×12 protocol.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from slidemate.core.agents.base import call_json_staged, json_request, slides_payload
from slidemate.core.errors import ModelOutputError
from slidemate.core.ingest import read_deck
from slidemate.core.pipelines.authoring import author_unit
from slidemate.core.policy import FULL_AUTHORING
from slidemate.core.prompts import load_prompt, prompt_sha, verify_manifest
from slidemate.core.types import Concept, Evidence, Task, to_dict
from slidemate.experiments.baselines import _parse_tasks
from slidemate.experiments.config import ExperimentConfig
from slidemate.experiments.pairing import digest
from slidemate.llm.factory import build_provider
from slidemate.llm.base import Message
from slidemate.llm.recorder import RecordingProvider

EVIDENCE_REPAIR = ('For this schema-repair attempt, return exactly one evidence span per task. '
 'Copy a short, contiguous, verbatim textual quotation from a supplied slide and cite that exact page number. '
 'Do not transliterate, rewrite, omit or replace any characters within the chosen quotation. '
 'Choose a relevant textual span rather than an equation containing font-specific symbols. '
 'All other task requirements and the learning goal remain unchanged.')


class EvidenceRepairProvider:
 def __init__(self, inner):
  self.inner=inner
  self.name=inner.name
 def complete(self, request):
  if request.tag=='questioner':
   request=replace(request,messages=request.messages+(Message('user',EVIDENCE_REPAIR),))
  return self.inner.complete(request)
 def describe(self):
  return self.inner.describe()

SYSTEMS=('slidemate','plain_llm','bloom_cot')
ALL_SYSTEMS=SYSTEMS+('autoslides_prompt','notebooklm')
GOAL_KINDS={
 'explain': ('explain','apply'),
 'apply': ('apply','diagnose'),
 'diagnose': ('diagnose','contrast'),
 'compare': ('contrast','apply'),
 'contrast': ('contrast','apply'),
}
BLOOM_LEVELS={
 'explain': ('understand','apply'),
 'apply': ('apply','analyze'),
 'diagnose': ('analyze','evaluate'),
 'compare': ('analyze','evaluate'),
 'contrast': ('understand','analyze'),
}

def load_inventory(path):
 data=json.loads(Path(path).read_text(encoding='utf-8'))
 if data.get('inventory_id') != 'five_lecture_concept_goal_v0_2':
  raise ValueError('Expected approved v0.2 inventory')
 if data.get('goals_per_lecture') != 6 or data.get('question_cap_per_goal_system') != 2:
  raise ValueError('Inventory does not match the approved six-goal/two-question design')
 return data

def source_hash(value):
 return digest(value)

def candidate_content(task):
 return to_dict(task)

def make_concept(cell, deck=None):
 page=cell['evidence_pages'][0]
 quote=cell.get('evidence_quote') or cell['goal']
 if deck is not None:
  slide=deck.slide(page)
  lines=[line.strip() for line in slide.text.splitlines() if line.strip()]
  if lines:
   quote=lines[0][:500]
 return Concept(id=cell['concept_id'], title=cell['concept'], definition=cell['goal'], page=page,
                evidence=(Evidence(page, quote),), objective=cell['goal'])

def slides_for(deck, cell):
 pages=cell.get('evidence_pages') or []
 slides=deck.slides_for_pages(pages)
 return slides or deck.slides

def goal_data(cell, deck, count):
 return {'language':deck.language,'concept':cell['concept'],'goal':cell['goal'],'goal_type':cell['goal_type'],
         'evidence_pages':cell.get('evidence_pages',[]),'evidence_context':cell.get('context',''),
         'slides':slides_payload(slides_for(deck,cell)),'count':count}

def generated_tasks(system, deck, cell, provider, params, retries, stages, question_indices=(1,2)):
 concept=make_concept(cell, deck)
 slides=slides_for(deck,cell)
 if system=='slidemate':
  # Generate each of the two retained questions in its own bounded request. This
  # prevents a long diagnose/rubric response from truncating the other question.
  kinds=GOAL_KINDS.get(cell['goal_type'],('explain','apply'))[:2]
  tasks={}
  for index, kind in enumerate(kinds, 1):
   if index not in question_indices: continue
   policy=replace(FULL_AUTHORING,kinds=(kind,),max_concepts=1)
   try:
    items=author_unit(concept,slides,deck,provider,policy,language=deck.language,params=params,stages=stages,id_prefix=f"{cell['goal_id']}-q{index}-")
    valid=[item.task for item in items if item.task is not None]
    if len(valid)==1:
     tasks[index]=valid[0]
    stages.append({'tag':'slot_result','question_index':index,'status':items[0].status if len(items)==1 else 'invalid',
                   'errors':[item.error for item in items if item.task is None],
                   'critic_feedback':[item.task.critique for item in items if item.status == 'flagged' and item.task is not None]})
   except Exception as exc:
    stages.append({'tag':'slot_result','question_index':index,'status':'failed',
                   'error_type':type(exc).__name__,'error':str(exc)})
  return tasks
 if system=='plain_llm':
  data=goal_data(cell,deck,2)
  req=json_request(load_prompt('baseline-plain-goal.v1.txt'),data,tag='baseline_plain_goal',params=params)
  tasks=call_json_staged(provider,req,stages,parse=lambda d:_parse_tasks(d,count=2,prefix=f"{cell['goal_id']}-plain-"),retries=retries)
  return {i:replace(t,concept_id=concept.id,page=concept.page,evidence=concept.evidence) for i,t in enumerate(tasks,1)}
 if system=='bloom_cot':
  data=goal_data(cell,deck,2); data['levels']=list(BLOOM_LEVELS.get(cell['goal_type'],('apply','analyze')))
  req=json_request(load_prompt('baseline-bloom-goal.v1.txt'),data,tag='baseline_bloom_goal',params=params)
  tasks=call_json_staged(provider,req,stages,parse=lambda d:_parse_tasks(d,count=2,prefix=f"{cell['goal_id']}-bloom-",with_bloom=True),retries=retries)
  return {i:replace(t,concept_id=concept.id,page=concept.page,evidence=concept.evidence) for i,t in enumerate(tasks,1)}
 raise ValueError(f'Unsupported live system {system}')

def write_jsonl(path, row):
 with Path(path).open('a',encoding='utf-8') as f:
  f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')

def stage_summary(stages):
 """Aggregate observed call telemetry without manufacturing unavailable costs."""
 stages=[x for x in stages if isinstance(x,dict)]
 def total(name):
  return sum(int(x.get(name,0) or 0) for x in stages)
 return {'calls':total('calls'),'latency_ms':total('latency_ms'),'prompt_tokens':total('prompt_tokens'),
         'completion_tokens':total('completion_tokens'),'cached':total('cached'),
         # Pricing is not configured by this runner; retain an explicit unknown.
         'cost_usd':None}

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--inventory',type=Path,default=Path('data/research/five_lecture_inventory_v0.2.json'))
 ap.add_argument('--output',type=Path,required=True)
 ap.add_argument('--config',type=Path)
 ap.add_argument('--run-id',default='goal-conditioned-20261120')
 ap.add_argument('--system',dest='systems',action='append',choices=SYSTEMS)
 ap.add_argument('--lecture',action='append',help='restrict to lecture IDs; repeatable')
 ap.add_argument('--missing-slots',type=Path,help='Generate only slots listed in a missing-slot JSONL ledger (SlideMate only)')
 ap.add_argument('--repair-evidence',action='store_true',help='Explicit supplemental schema-repair instruction; requires --missing-slots')
 ap.add_argument('--dry-run',action='store_true')
 ap.add_argument('--retries',type=int,default=1)
 args=ap.parse_args()
 if args.repair_evidence and not args.missing_slots:
  raise SystemExit('--repair-evidence requires an explicit missing-slot ledger')
 inv=load_inventory(args.inventory)
 systems=tuple(args.systems or SYSTEMS)
 missing=None
 if args.missing_slots:
  missing=[json.loads(line) for line in args.missing_slots.read_text().split('\n') if line.strip()]
  if not missing or any(r['system'] != 'slidemate' for r in missing):
   raise SystemExit('--missing-slots requires a nonempty SlideMate-only ledger')
  systems=('slidemate',)
 selected=set(args.lecture or [])
 rows=[r for r in inv['strata'] if not selected or r['lecture_id'] in selected]
 if selected and {r['lecture_id'] for r in rows} != selected:
  raise SystemExit('Unknown lecture in --lecture')
 if missing is not None:
  rows=[r for r in rows if any(m['lecture_id']==r['lecture_id'] and m['goal_id']==r['goal_id'] for m in missing)]
  expected={f"slidemate|{r['lecture_id']}|{r['goal_id']}|q{q}" for r in rows for q in (1,2)}
  ids=[m['item_id'] for m in missing]
  if len(set(ids))!=len(ids) or any(m['item_id'] not in expected or m['item_id']!=f"slidemate|{m['lecture_id']}|{m['goal_id']}|{m['slot']}" for m in missing):
   raise SystemExit('Missing-slot ledger has duplicate, unknown or inconsistent slots')
 if (args.output/'generation-manifest.json').exists() or (args.output/'candidates.jsonl').exists():
  raise SystemExit('Output already contains a run; use a new directory to preserve evidence')
 verify_manifest(['questioner.v2.txt','critic.v1.txt','baseline-plain-goal.v1.txt','baseline-bloom-goal.v1.txt'])
 out=args.output; out.mkdir(parents=True,exist_ok=True)
 manifest_path=out/'generation-manifest.json'; cand_path=out/'candidates.jsonl'; calls_path=out/'calls.jsonl'; coverage_path=out/'coverage.json'
 cand_path.touch(exist_ok=True)
 slots=[{'slot_id':f'{s}|{r["lecture_id"]}|{r["goal_id"]}|q{q}','system':s,'lecture_id':r['lecture_id'],'revision':r['revision'],'language':r['language'],'replicate':r['replicate'],'concept_id':r['concept_id'],'goal_id':r['goal_id'],'question_index':q,'status':'planned'} for s in systems for r in rows for q in (1,2)]
 manifest={'schema_version':'slidemate.goal_conditioned_generation_run.v1','status':'dry_run' if args.dry_run else 'running','run_id':args.run_id,'inventory_id':inv['inventory_id'],'systems':list(systems),'planned_slots':len(slots),'prompt_hashes':{n:prompt_sha(n) for n in ('questioner.v2.txt','critic.v1.txt','baseline-plain-goal.v1.txt','baseline-bloom-goal.v1.txt')},'provider':None}
 manifest['runner_sha256']=__import__('hashlib').sha256(Path(__file__).read_bytes()).hexdigest()
 manifest['generation_budget']={'baseline_schema_retries':args.retries,'slidemate_policy':to_dict(FULL_AUTHORING),'recovery_rounds':1 if missing is not None else 0}
 if args.repair_evidence:
  manifest['supplemental_evidence_repair']={'instruction':EVIDENCE_REPAIR,'sha256':digest(EVIDENCE_REPAIR),'deviation':'supplemental schema recovery after the original run; report separately'}
 manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
 coverage={}
 for s in systems:
  for lid in sorted({r['lecture_id'] for r in rows}):
   coverage[(s,lid)]={'system':s,'lecture_id':lid,'goals':sum(1 for r in rows if r['lecture_id']==lid),'requested_slots':2*sum(1 for r in rows if r['lecture_id']==lid),'generation_calls':0,'returned':0,'valid':0,'failed':0,'invalid':0,'unmatched':0,'surplus':0}
 if missing is not None:
  slots[:]=[slot for slot in slots if any(m['item_id']==slot['slot_id'] for m in missing)]
  manifest['planned_slots']=len(slots)
  manifest['recovery_source']=str(args.missing_slots)
  for (system,lid),entry in coverage.items():
   entry['requested_slots']=sum(m['lecture_id']==lid for m in missing)
  manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
 if args.dry_run:
  coverage_path.write_text(json.dumps({'run_id':args.run_id,'status':'dry_run','rows':list(coverage.values())},indent=2,ensure_ascii=False)+'\n')
  print(json.dumps({'status':'dry_run','slots':len(slots),'systems':list(systems),'lectures':sorted({r['lecture_id'] for r in rows})}))
  return 0
 if not args.config: raise SystemExit('live mode requires --config')
 try:
  config=ExperimentConfig.from_file(args.config,env=os.environ)
 except Exception as exc:
  status='blocked_config_error'
  manifest.update({'status':status,'blocked_reason':f'{type(exc).__name__}: {exc}'})
  manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
  coverage_path.write_text(json.dumps({'run_id':args.run_id,'status':status,'blocked_reason':f'{type(exc).__name__}: {exc}','rows':list(coverage.values())},indent=2,ensure_ascii=False)+'\n')
  raise SystemExit(f'{type(exc).__name__}: {exc}')
 key_name=config.provider.get('api_key_env')
 if key_name and not os.environ.get(key_name):
  manifest['status']='blocked_missing_credential'
  manifest['blocked_reason']=f'Missing required environment variable {key_name}'
  manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
  coverage_path.write_text(json.dumps({'run_id':args.run_id,'status':'blocked_missing_credential','blocked_reason':f'Missing required environment variable {key_name}','rows':list(coverage.values())},indent=2,ensure_ascii=False)+'\n')
  raise SystemExit(f'Missing required environment variable {key_name}; set it in this shell before live generation')
 provider=build_provider(config.provider,env=os.environ)
 provider=RecordingProvider(provider,out/'provider-records.private.jsonl',run_id=args.run_id,store_text=True)
 if args.repair_evidence:
  provider=EvidenceRepairProvider(provider)
 manifest['provider']=provider.describe(); manifest['params']=config.generation_params().to_dict(); manifest['status']='running'; manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
 decks={lid:read_deck(Path('data/lectures')/lid) for lid in {r['lecture_id'] for r in rows}}
 for system in systems:
  for cell in rows:
   key=(system,cell['lecture_id']); stages=[]; started=time.time()
   question_indices=tuple(int(m['slot'][1:]) for m in missing if m['lecture_id']==cell['lecture_id'] and m['goal_id']==cell['goal_id']) if missing is not None else (1,2)
   try:
    tasks=generated_tasks(system,decks[cell['lecture_id']],cell,provider,config.generation_params(),args.retries,stages,question_indices)
    returned=len(tasks); status='ok'
    for q,task in tasks.items():
     content=candidate_content(task)
     cid=f'{system}|{cell["lecture_id"]}|{cell["goal_id"]}|q{q}'
     row={**{k:cell[k] for k in ('lecture_id','revision','language','replicate')},'candidate_id':cid,'system':system,'run_id':args.run_id,'item_id':cid,'generation_id':f'{system}|{cell["lecture_id"]}|{args.run_id}','content':content,'content_hash':digest(content),'provenance':{'acquisition':'generated','acquisition_id':args.run_id,'input_hash':digest(cell['context']),'provider':provider.describe(),'prompt_hashes':manifest['prompt_hashes'],'goal_treatment':'generation','started_at':started}}
     write_jsonl(cand_path,row)
    telemetry=stage_summary(stages)
    coverage[key]['generation_calls'] += telemetry['calls'] or 1
    coverage[key].setdefault('latency_ms',0); coverage[key]['latency_ms'] += telemetry['latency_ms']
    coverage[key].setdefault('prompt_tokens',0); coverage[key]['prompt_tokens'] += telemetry['prompt_tokens']
    coverage[key].setdefault('completion_tokens',0); coverage[key]['completion_tokens'] += telemetry['completion_tokens']
    coverage[key]['returned'] += returned; coverage[key]['valid'] += min(returned,2); coverage[key]['invalid'] += max(0,len(question_indices)-returned); coverage[key]['surplus'] += max(0,returned-2)
    if returned < len(question_indices): status='partial'
    coverage[key]['status']=status
    call_row={'system':system,'lecture_id':cell['lecture_id'],'goal_id':cell['goal_id'],'status':status,'returned':returned,'stages':stages,**telemetry}
   except Exception as exc:
    status='failed'; telemetry=stage_summary(stages); coverage[key]['generation_calls'] += telemetry['calls']; coverage[key]['failed'] += 1
    coverage[key].setdefault('latency_ms',0); coverage[key]['latency_ms'] += telemetry['latency_ms']
    coverage[key].setdefault('prompt_tokens',0); coverage[key]['prompt_tokens'] += telemetry['prompt_tokens']
    coverage[key].setdefault('completion_tokens',0); coverage[key]['completion_tokens'] += telemetry['completion_tokens']
    coverage[key]['status']='failed'
    call_row={'system':system,'lecture_id':cell['lecture_id'],'goal_id':cell['goal_id'],'status':'failed','error_type':type(exc).__name__,'error':str(exc),'stages':stages,**telemetry}
   write_jsonl(calls_path,call_row)
   print(json.dumps({'system':system,'lecture':cell['lecture_id'],'goal':cell['goal_id'],'status':status,'returned':call_row.get('returned',0),'requested':len(question_indices)}),flush=True)
   coverage_path.write_text(json.dumps({'run_id':args.run_id,'status':'running','rows':list(coverage.values())},indent=2,ensure_ascii=False)+'\n')
 total_returned=sum(int(v['returned']) for v in coverage.values())
 total_failed=sum(int(v['failed']) for v in coverage.values())
 total_requested=sum(int(v['requested_slots']) for v in coverage.values())
 final_status='failed' if total_returned == 0 else ('partial' if total_failed or total_returned < total_requested else 'complete')
 manifest['status']=final_status; manifest['coverage_path']=str(coverage_path); manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
 coverage_path.write_text(json.dumps({'run_id':args.run_id,'status':final_status,'rows':list(coverage.values())},indent=2,ensure_ascii=False)+'\n')
 print(json.dumps({'status':final_status,'candidates':str(cand_path),'coverage':str(coverage_path)}))
 return 0 if final_status == 'complete' else 1

if __name__=='__main__': raise SystemExit(main())
