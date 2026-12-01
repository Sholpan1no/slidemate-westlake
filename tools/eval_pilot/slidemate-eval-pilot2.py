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
source = env['SLIDEMATE_SOURCE_ADDRESS']
class BoundHTTPSHandler(urlrequest.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(lambda host, **kw: http.client.HTTPSConnection(host, source_address=(source, 0), **kw), req)
urlrequest.install_opener(urlrequest.build_opener(BoundHTTPSHandler()))
sys.path.insert(0, str(worktree/'src'))
from slidemate.evaluation.judge import judge
mode=sys.argv[1]
base=worktree/'results/eval_v1/pilot2'
config=worktree/'experiments/configs/eval_v1.json'
if mode=='canaries':
    items=base/'canaries_prepared/items.jsonl'
    out=base/'v1_canaries'
    kwargs={}
elif mode=='sample':
    selection=json.loads((base/'selection.json').read_text())
    items=worktree/'results/eval_v1/prepared/items.jsonl'
    out=base/'v1_sample'
    kwargs={'item_ids':[r['item_id'] for r in selection['items']], 'systems':selection['systems']}
else:
    raise SystemExit('Expected canaries or sample')
manifest=judge(config,items,out,root=source_root,**kwargs)
(out/'config.json').write_bytes(config.read_bytes())
print(json.dumps({'run':mode,'counts':manifest['counts'],'returned_models':manifest['returned_models'],
                  'token_totals':manifest['token_totals']},indent=2),flush=True)
