"""One model-list GET and at most two approved synthetic capability probes."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import runpy
import time
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError

root=Path('/Users/sholpanamankeldy/Documents/slidemate-evaluation-v1')
config_path=root/'experiments/configs/eval_v1.json'
before=config_path.read_bytes()
config=json.loads(before)
provider=config['judge']['provider']
runtime=runpy.run_path('/Users/sholpanamankeldy/Documents/slidemate-westlake/tools/research_execution.py')
env=runtime['private_environment']()
os.environ.update(env)
source=env['SLIDEMATE_SOURCE_ADDRESS']
class BoundHTTPSHandler(urlrequest.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(lambda host, **kw: http.client.HTTPSConnection(host,source_address=(source,0),**kw),req)
opener=urlrequest.build_opener(BoundHTTPSHandler())
key=env[provider['api_key_env']]
base=provider['base_url'].rstrip('/')
out=root/'results/eval_v1/pilot2/capability_probe'
out.mkdir(parents=True,exist_ok=True)
report={'model':provider['model'],'config_sha256':hashlib.sha256(before).hexdigest(),
        'config_changed':False,'automatic_retries':False,'requests':[]}

def call(path,body=None):
    headers={'Authorization':'Bearer '+key,'Accept':'application/json'}
    payload=None
    if body is not None:
        headers['Content-Type']='application/json'
        payload=json.dumps(body).encode()
    req=urlrequest.Request(base+path,data=payload,headers=headers)
    started=time.monotonic()
    record={'method':'GET' if body is None else 'POST','path':path}
    if body is not None:record['request']=body
    try:
        with opener.open(req,timeout=provider['timeout_s']) as response:
            data=response.read()
            record['http_status']=response.status
    except HTTPError as exc:
        record['http_status']=exc.code
        data=exc.read()
    except (URLError,OSError) as exc:
        record['transport_error']=type(exc).__name__
        data=b''
    record['latency_s']=round(time.monotonic()-started,3)
    # Synthetic responses only; never persist headers or credentials.
    text=data.decode('utf-8',errors='replace').replace(key,'[REDACTED]')
    try:record['response']=json.loads(text)
    except ValueError:record['response_text']=text[:4000]
    report['requests'].append(record)
    (out/'probe_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return record

models=call('/models')
print('GET /models:',models.get('http_status',models.get('transport_error')),flush=True)
listed=(models.get('response') or {}).get('data',[])
print('GLM model entries:',json.dumps([r for r in listed if 'glm' in str(r.get('id','')).lower()]),flush=True)

probes=[
 'Return only a JSON object with the single key "result" whose integer value is 2 + 3.',
 'A synthetic box contains 3 red beads and 2 blue beads. Two beads are drawn uniformly without replacement. Return only JSON with "numerator" and "denominator" for the reduced probability that both are red.'
]
for number,prompt in enumerate(probes,1):
    body={'model':provider['model'],'messages':[{'role':'user','content':prompt}],
          'temperature':0,'top_p':1,'seed':config['seed'],
          'max_tokens':config['judge']['max_tokens'],
          'thinking':{'type':'disabled'}}
    if config['judge']['json_mode']:body['response_format']={'type':'json_object'}
    # extra_body fields are merged at the JSON root, matching slidemate.llm.
    record=call('/chat/completions',body)
    response=record.get('response') or {}
    summary={'probe':number,'http_status':record.get('http_status'),
             'transport_error':record.get('transport_error'),'latency_s':record['latency_s']}
    if isinstance(response,dict):
        summary['model']=response.get('model')
        summary['usage']=response.get('usage')
        summary['error']=response.get('error')
        summary['choices']=[{'finish_reason':c.get('finish_reason'),
            'message_fields':list((c.get('message') or {}).keys()),
            'content':(c.get('message') or {}).get('content'),
            'reasoning_chars':len((c.get('message') or {}).get('reasoning_content') or '')}
            for c in response.get('choices',[])]
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    if record.get('http_status')!=200:
        print('Stopping after non-success; no automatic retries.',flush=True)
        break
report['config_changed']=config_path.read_bytes()!=before
(out/'probe_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print('Config unchanged:',not report['config_changed'],flush=True)
