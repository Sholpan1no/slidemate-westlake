"""Run only the approved 60-item evaluation pilot through the campus route."""
import http.client
import json
import os
from pathlib import Path
import runpy
import sys
from urllib import request as urlrequest

source_root = Path('/Users/sholpanamankeldy/Documents/slidemate-westlake')
worktree = Path('/Users/sholpanamankeldy/Documents/slidemate-evaluation-v1')
runtime = runpy.run_path(str(source_root/'tools/research_execution.py'))
env = runtime['private_environment']()
runtime['check_hpc_network'](env)
os.environ.update(env)
for k in ('http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY'): os.environ.pop(k,None)
source = env['SLIDEMATE_SOURCE_ADDRESS']
class BoundHTTPSHandler(urlrequest.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(lambda host, **kw: http.client.HTTPSConnection(host, source_address=(source, 0), **kw), req)
urlrequest.install_opener(urlrequest.build_opener(urlrequest.ProxyHandler({}), BoundHTTPSHandler()))
sys.path.insert(0, str(worktree/'src'))
from slidemate.evaluation.judge import judge
out=worktree/'results/eval_v1/full'
out.mkdir(parents=True,exist_ok=True)
config=worktree/'experiments/configs/eval_v1.json'
manifest=judge(config,worktree/'results/eval_v1/prepared/items.jsonl',out/'judge',root=source_root,workers=int(os.environ.get('EVAL_WORKERS','3')))
print(json.dumps({'counts':manifest['counts'],'token_totals':manifest['token_totals']},indent=2),flush=True)
