"""Model list + synthetic no-thinking probes (no lecture data). Writes results/eval_v1/probe/."""
import http.client, json, os, runpy, sys, time
from pathlib import Path
from urllib import request as R
src = Path(os.environ.get('SLIDEMATE_SOURCE_ROOT', Path(__file__).resolve().parents[2]))
out = Path(__file__).resolve().parents[2]/'results/eval_v1/probe'
rt = runpy.run_path(str(src/'tools/research_execution.py'))
env = rt['private_environment'](); rt['check_hpc_network'](env)
addr = env['SLIDEMATE_SOURCE_ADDRESS']
class H(R.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(lambda h, **kw: http.client.HTTPSConnection(h, source_address=(addr, 0), **kw), req)
op = R.build_opener(R.ProxyHandler({}), H())
base = 'https://hpc-api.westlake.edu.cn/v1'; hdr = {'Authorization': 'Bearer '+env['SLIDEMATE_API_KEY'], 'Content-Type': 'application/json'}
def call(method, path, body=None):
    t = time.time()
    req = R.Request(base+path, data=json.dumps(body).encode() if body else None, headers=hdr, method=method)
    try:
        with op.open(req, timeout=300) as r: return json.loads(r.read()), time.time()-t
    except Exception as e:
        return {'error': f'{type(e).__name__}: {getattr(e, "read", lambda: b"")()[:300]!r} {e}'}, time.time()-t
models, _ = call('GET', '/models')
ids = [m['id'] for m in models.get('data', [])]
print('models:', ids)
msg = [{'role': 'system', 'content': 'Return only JSON.'},
       {'role': 'user', 'content': 'Lecture: "Water boils at 100 C at sea level." Question: "At sea level water boils at 90 C." Return {"supported": true|false, "quote": "<exact lecture quote>"}.'}]
variants = {'default': {}, 'ctk_false': {'chat_template_kwargs': {'enable_thinking': False}},
            'top_false': {'enable_thinking': False}, 'nothink_tag': {'_suffix': ' /no_think'}}
targets = [m for m in ids if 'qwen' in m.lower()] or ['Qwen']
res = {'models': ids, 'probes': []}
for model in targets[:4]:
    for name, extra in variants.items():
        extra = dict(extra); suf = extra.pop('_suffix', '')
        m = [msg[0], {'role': 'user', 'content': msg[1]['content']+suf}]
        body = {'model': model, 'messages': m, 'temperature': 0, 'max_tokens': 2000, 'response_format': {'type': 'json_object'}, **extra}
        r, dt = call('POST', '/chat/completions', body)
        ch = (r.get('choices') or [{}])[0]; mm = ch.get('message', {})
        row = {'model': model, 'variant': name, 'returned_model': r.get('model'), 'finish': ch.get('finish_reason'),
               'reasoning_chars': len(mm.get('reasoning_content') or mm.get('reasoning') or ''),
               'think_in_content': '<think>' in (mm.get('content') or ''), 'content': (mm.get('content') or '')[:160],
               'usage': r.get('usage'), 'secs': round(dt, 1), 'error': r.get('error')}
        res['probes'].append(row); print(json.dumps(row, ensure_ascii=False), flush=True)
(out/'probe_results.json').write_text(json.dumps(res, indent=2, ensure_ascii=False))
