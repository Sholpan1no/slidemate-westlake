"""Retry only failed pilot slots; retain accepted tasks and record provenance."""
import json, os, shutil, sys
from pathlib import Path
from dataclasses import replace
from slidemate.core.ingest import read_deck
from slidemate.core.types import Catalog, Task, from_dict, to_dict
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.pipelines.authoring import author_unit, concept_slides
from slidemate.llm.factory import build_provider
from slidemate.llm.base import GenerationParams
from slidemate.llm.recorder import RecordingProvider
from pilot_slidemate_ten_v3 import InputRecorder, save, sha
source, output = map(Path,sys.argv[1:3])
config=json.loads(Path('experiments/configs/westlake_smoke_one_lecture.json').read_text())
lecture='beijing_normal_uni'; src=source/lecture
output.mkdir(); out=output/lecture;out.mkdir()
shutil.copytree(src/'inputs',out/'inputs')
for n in ('catalog.json','allocation.json'):shutil.copy2(src/n,out/n)
save(output/'config.json',config)
deck=read_deck(out/'inputs'); catalog=from_dict(Catalog,json.loads((src/'catalog.json').read_text()))
items=json.loads((src/'items.json').read_text()); allocation=json.loads((src/'allocation.json').read_text())
policy=AuthoringPolicy(**config['policy']);params=GenerationParams(**config['params']);prompts=DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify()
provider=InputRecorder(RecordingProvider(build_provider(config['provider'],env=os.environ),out/'calls.private.jsonl',run_id=output.name,store_text=True),out/'requests.private.jsonl')
provenance=[]; stages=[]; index=0
for unit in allocation['units']:
 concept=catalog.concept(unit['concept_id']);slides=concept_slides(deck,concept)
 for local,kind in enumerate(unit['kinds']):
  old=items[index]; original=sha(json.dumps(old,sort_keys=True).encode())
  if old['status']!='ok':
   peers=tuple(from_dict(Task,r['task']) for r in items if r['status']=='ok' and r.get('task'))
   result=author_unit(concept,slides,replace(deck,slides=slides),provider,replace(policy,kinds=(kind,)),language=deck.language,prompts=prompts,params=params,index_offset=unit['bloom_index_offset']+local,id_prefix=f'{concept.id}-q',accepted_tasks=peers,stages=stages)
   item=result[0]
   if item.task: item=replace(item,task=replace(item.task,id=allocation['slots'][index]['task_id']))
   items[index]=to_dict(item)
  provenance.append(dict(index=index,source=str(source),source_sha256=original,action='retained' if old['status']=='ok' else 'regenerated'))
  index+=1;save(out/'items.partial.json',items);save(out/'stages.json',stages);save(output/'provenance.json',provenance)
save(out/'items.json',items)
print({s:sum(r['status']==s for r in items) for s in ('ok','flagged','invalid','error')})
