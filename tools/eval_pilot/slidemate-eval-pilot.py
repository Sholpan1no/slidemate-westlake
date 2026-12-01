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
selection = json.loads((worktree/'results/eval_v1/pilot_selection.json').read_text())
manifest = judge(worktree/'experiments/configs/eval_v1.json',
                 worktree/'results/eval_v1/prepared/items.jsonl',
                 worktree/'results/eval_v1/pilot_8000',
                 limit=int(sys.argv[1]) if len(sys.argv)>1 else 1, item_ids=selection['item_ids'][:1] if len(sys.argv)<2 or sys.argv[1]=='1' else selection['item_ids'], systems=selection['systems'], root=source_root)
print(json.dumps({'counts':manifest['counts'],'returned_models':manifest['returned_models'],
                  'token_totals':manifest['token_totals']}, indent=2))
