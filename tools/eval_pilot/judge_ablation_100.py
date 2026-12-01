"""Blinded Qwen forms for the matched SlideMate ablation cohort."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextvars
import hashlib
import http.client
import json
import os
from pathlib import Path
import runpy
import sys
import threading
import unicodedata
from urllib import request as urlrequest

ROOT = Path(__file__).resolve().parents[2]
ARMS = ('full', 'no_critic', 'no_bloom', 'no_evidence', 'no_open')
FIELDS = ('bloom_apply_plus','target_bloom_met','grounded_in_lecture','has_exact_quote',
          'diagnostic_value','is_open_ended','evidence_quote','brief_reason')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    os.replace(tmp,path)


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def quote_found(quote, context):
    value=normalized(quote)
    return bool(value) and value in context


def parse(text):
    data=json.loads(text[text.index('{'):text.rindex('}')+1])
    if not isinstance(data,dict) or set(data)!=set(FIELDS):raise ValueError('wrong JSON keys')
    for key in ('bloom_apply_plus','grounded_in_lecture','has_exact_quote','is_open_ended'):
        if type(data[key]) is not bool:raise ValueError(f'{key}: expected boolean')
    if data['target_bloom_met'] is not None and type(data['target_bloom_met']) is not bool:
        raise ValueError('target_bloom_met: expected boolean or null')
    if type(data['diagnostic_value']) is not int or data['diagnostic_value'] not in (0,1,2):
        raise ValueError('diagnostic_value: expected integer 0 to 2')
    if not isinstance(data['evidence_quote'],str) or not isinstance(data['brief_reason'],str):
        raise ValueError('quote/reason: expected strings')
    return data


def campus_route(source):
    runtime=runpy.run_path(str(source/'tools/research_execution.py'))
    env=runtime['private_environment']();runtime['check_hpc_network'](env);os.environ.update(env)
    for key in ('http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY'):os.environ.pop(key,None)
    address=env['SLIDEMATE_SOURCE_ADDRESS']
    class BoundHTTPSHandler(urlrequest.HTTPSHandler):
        def https_open(self,req):
            return self.do_open(lambda host,**kwargs:http.client.HTTPSConnection(host,source_address=(address,0),**kwargs),req)
    urlrequest.install_opener(urlrequest.build_opener(urlrequest.ProxyHandler({}),BoundHTTPSHandler()))


def transport_failure(path):
    if not path.exists():return False
    result=json.loads(path.read_text())
    return result['status']=='judge_failed' and any(
        marker in (result.get('error') or '') for marker in ('HTTP 429','timeout','network'))


def judge(source, arm, workers, limit, retry_transport=False):
    if arm not in ARMS:raise ValueError(arm)
    campus_route(source)
    sys.path.insert(0,str(source/'src'))
    from slidemate.core.ingest import read_deck
    from slidemate.llm.base import GenerationParams,Message,Request
    from slidemate.llm.factory import build_provider
    from slidemate.llm.recorder import RecordingProvider
    out=ROOT/'results/ablation_100'
    selected=json.loads((out/'selection.json').read_text())['slots']
    config_path=ROOT/'experiments/configs/eval_v1.json'
    config=json.loads(config_path.read_text())
    prompt_path=ROOT/'src/slidemate/evaluation/prompts/ablation.v1.txt'
    prompt=prompt_path.read_text()
    params=GenerationParams(temperature=0,top_p=1,seed=1,max_tokens=config['judge']['max_tokens'],json_mode=True)
    arm_dir=out/'judge'/arm;arm_dir.mkdir(parents=True,exist_ok=True)
    save(arm_dir/'manifest.json',{'arm':arm,'selection_sha256':sha(out/'selection.json'),
                                  'prompt_sha256':sha(prompt_path),'config_sha256':sha(config_path),
                                  'model':config['judge']['provider']['model'],'params':params.to_dict(),
                                  'generation_manifest_sha256':sha(out/'generation'/arm/'manifest.json')})
    context=contextvars.ContextVar('ablation_judge_item',default=None)
    provider=RecordingProvider(build_provider(config['judge']['provider'],env=os.environ),
                               arm_dir/'calls.jsonl',run_id=f'ablation_100/judge/{arm}',
                               item_context=context,store_text=False)
    decks={};catalogs={};contexts={};lock=threading.Lock()
    for row in selected:
        run=row['run']
        if run not in decks:
            path=source/'runs'/run
            if sha(path/'inputs/deck.json')!=row['deck_sha256'] or sha(path/'catalog.json')!=row['catalog_sha256']:
                raise ValueError(f'input changed: {run}')
            deck=read_deck(path/'inputs')
            decks[run]=deck
            catalogs[run]={c['id']:c for c in json.loads((path/'catalog.json').read_text())['concepts']}
            contexts[run]='\n\n'.join(f"[p.{s.page}]\n{s.grounding_text().strip()}" for s in deck.slides if s.grounding_text().strip())
    def worker(row):
        item_id=row['item_id'];dest=arm_dir/(item_id.replace(':','__')+'.json')
        if dest.exists() and not (retry_transport and transport_failure(dest)):
            return json.loads(dest.read_text())
        previous=json.loads(dest.read_text()) if dest.exists() else None
        token=context.set(item_id)
        try:
            generated=json.loads((out/'generation'/arm/(item_id.replace(':','__')+'.json')).read_text())
            task=generated.get('task')
            if task is None or generated['status'] not in ('ok','flagged'):
                result={'item_id':item_id,'arm':arm,'status':'generation_failed','form':None,'error':generated.get('error')}
            else:
                concept=catalogs[row['run']][row['concept_id']]
                lecture=contexts[row['run']]
                data={'lecture_context':lecture,'target_concept':concept['title'],
                      'target_learning_goal':concept.get('objective',''),'target_kind':row['kind'],
                      'target_bloom':row['target_bloom'],
                      'question_format_constraint':'multiple choice' if arm=='no_open' else 'constructed response',
                      'generated_item':{key:task.get(key) for key in ('question','reference_answer','evidence','rubric','anticipated_misconceptions','stimulus','options')}}
                user=json.dumps(data,ensure_ascii=False)
                request=Request(system=prompt,messages=(Message('user',user),),params=params,tag='ablation_judge')
                raws=[]
                try:
                    response=provider.complete(request);raws.append(response.text)
                    try:form=parse(response.text)
                    except Exception as exc:
                        repair=Request(system=prompt,messages=(Message('user',user),Message('assistant',response.text),
                            Message('user',f'Invalid form: {type(exc).__name__}: {exc}. Return only the complete corrected JSON object.')),
                            params=params,tag='ablation_judge_repair')
                        response=provider.complete(repair);raws.append(response.text);form=parse(response.text)
                    context_norm=normalized(lecture)
                    evidence_quotes=[e['quote'] for e in (task.get('evidence') or []) if isinstance(e,dict) and isinstance(e.get('quote'),str)]
                    exact=any(quote_found(q,context_norm) for q in evidence_quotes)
                    all_cited=all(quote_found(q,context_norm) for q in evidence_quotes)
                    support_quote=quote_found(form['evidence_quote'],context_norm) if form['evidence_quote'] else False
                    form['has_exact_quote']=bool(exact)
                    form['grounded_in_lecture']=bool(form['grounded_in_lecture'] and all_cited and support_quote)
                    form['is_open_ended']=bool(form['is_open_ended'] and not task.get('options'))
                    result={'item_id':item_id,'arm':arm,'status':'ok','form':form,'raw':raws,
                            'model':response.model,'request_sha':request.fingerprint()}
                except Exception as exc:
                    result={'item_id':item_id,'arm':arm,'status':'judge_failed','form':None,'raw':raws,
                            'error':f'{type(exc).__name__}: {exc}','request_sha':request.fingerprint()}
            if previous:result['previous_attempt']={'status':previous['status'],'error':previous.get('error')}
            with lock:save(dest,result)
            return result
        finally:context.reset(token)
    pending=[row for row in selected if (not (arm_dir/(row['item_id'].replace(':','__')+'.json')).exists()
             or (retry_transport and transport_failure(arm_dir/(row['item_id'].replace(':','__')+'.json'))))
             and (out/'generation'/arm/(row['item_id'].replace(':','__')+'.json')).exists()]
    if limit is not None:pending=pending[:limit]
    results=[]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures=[executor.submit(contextvars.copy_context().run,worker,row) for row in pending]
        for future in as_completed(futures):
            results.append(future.result())
            if len(results)%10==0:print(json.dumps({'arm':arm,'judged_new':len(results),
                                                     'statuses':dict(Counter(x['status'] for x in results))}),flush=True)
    print(json.dumps({'arm':arm,'new':len(results),'statuses':dict(Counter(x['status'] for x in results))}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-root',type=Path,required=True)
    p.add_argument('--arm',choices=ARMS,required=True)
    p.add_argument('--workers',type=int,default=3)
    p.add_argument('--limit',type=int)
    p.add_argument('--retry-transport',action='store_true')
    x=p.parse_args();judge(x.source_root,x.arm,x.workers,x.limit,x.retry_transport)
if __name__=='__main__':main()
