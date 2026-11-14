#!/usr/bin/env python3
"""Rebuild fictional seven-pair acceptance artifacts; never calls providers."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from slidemate.experiments.pairing import digest, freeze
from slidemate.experiments.frozen_judging import execute


def build(destination):
    destination = Path(destination)
    strata, candidates, mappings = [], [], []
    for n in range(1,8):
        s = dict(lecture_id='A' if n<5 else 'B', revision='fiction-v1', language='en', replicate='1', concept_id=f'c{n}', goal_id=f'g{n}', concept=f'Fictional concept {n}', goal='Identify the erroneous algebra step', context='Checked fictional evidence: adding the same quantity preserves equality.')
        strata.append(s)
        for system in ('slidemate','baseline'):
            cid=f'{system}-p{n}'
            content=dict(kind='diagnosis', question='Which step is erroneous?', reference_answer='Step two; subtract the same quantity on both sides.', stimulus='x+1=3; x=3+1; x=4')
            candidates.append({**{k:s[k] for k in ('lecture_id','revision','language','replicate')}, 'candidate_id':cid,'system':system,'run_id':system+'-fiction','item_id':cid,'generation_id':system+'-'+s['lecture_id'],'content':content,'content_hash':digest(content),'provenance':{'synthetic':True}})
            mappings.append(dict(candidate_id=cid,concept_id=s['concept_id'],goal_id=s['goal_id'],mapper='synthetic-author',reviewer='fixture-review',eligible=True,reasons=[]))
    protocol=dict(version=1,retention_cap=1,selection_seed=7,systems=['slidemate','baseline'],retry_attempts=2,bootstrap_seed=20261114,bootstrap_replicates=10000)
    inputs=dict(inventory=dict(version=1,strata=strata),candidates=candidates,mappings=mappings,protocol=protocol)
    bundle=freeze(**inputs)
    destination.mkdir(parents=True,exist_ok=True)
    def save(name,value): (destination/name).write_text(json.dumps(value,indent=2)+'\n')
    save('inputs.json',inputs); save('bundle.json',bundle)
    records=destination/'orders.jsonl'
    if records.exists(): records.unlink()
    def call(model,prompt,payload):
        n=int(payload['concept_id'][1:]); order='ab' if counters.get((model,n),0)%2==0 else 'ba'
        counters[(model,n)]=counters.get((model,n),0)+1
        if (model=='primary' and n==7) or (model=='secondary' and n==3): raise RuntimeError('synthetic transport failure')
        votes={1:'a',2:'a',3:'a',4:'tie',5:'b',6:('a' if order=='ab' else 'b'),7:'a'}
        vote=votes[n]
        if model=='secondary': vote={1:'a',2:'b',4:'tie',5:'b',6:'a',7:'a'}[n]
        raw=vote if order=='ab' or vote=='tie' else {'a':'b','b':'a'}[vote]
        return dict(preferred=raw,rationale='Synthetic engineering fixture only')
    counters={}
    execute(bundle,{'primary':'primary','secondary':'secondary'},records,call)
    save('expected.json',dict(primary=dict(frozen=7,valid=6,wins=3,losses=1,ties=2,explicit_ties=1,disagreement_ties=1,score=2/3,decisive_only=3/4),shared=dict(n=5,agreement=3/5,kappa=7/17)))
    return bundle


if __name__=='__main__': build(sys.argv[1])
