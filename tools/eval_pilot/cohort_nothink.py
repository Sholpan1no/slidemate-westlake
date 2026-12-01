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
base=worktree/'results/eval_v1/pilot2'
out=base/'qwen_nothink'
out.mkdir(parents=True,exist_ok=True)
(out/'config.json').write_bytes((worktree/'experiments/configs/eval_v1.json').read_bytes())
config=out/'config.json'
selection=json.loads((base/'selection.json').read_text())
for name,items,kwargs in [
 ('canaries',base/'canaries_prepared/items.jsonl',{}),
 ('sample',worktree/'results/eval_v1/prepared/items.jsonl',{'item_ids':[r['item_id'] for r in selection['items']],'systems':selection['systems']})]:
    run=out/name
    if (run/'forms.jsonl').exists():
        raise SystemExit('Refusing to rerun an option B cohort: '+name)
    manifest=judge(config,items,run,root=source_root,**kwargs)
    print(json.dumps({'cohort':name,'counts':manifest['counts'],'token_totals':manifest['token_totals']},indent=2),flush=True)
    if name=='canaries' and manifest['counts']['ok']==0:
        raise SystemExit('No valid canary forms; stopping before source questions.')
