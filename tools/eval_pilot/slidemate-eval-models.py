import json
import os
import http.client
import runpy
from urllib import request as urlrequest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
config = json.loads(Path('/Users/sholpanamankeldy/Documents/slidemate-evaluation-v1/experiments/configs/eval_v1.json').read_text())
provider = config['judge']['provider']
key = os.environ.get(provider['api_key_env'])
if not key:
    key = json.loads((Path.home()/'.config/slidemate/research-credentials.json').read_text())[provider['api_key_env']]
runtime = runpy.run_path('/Users/sholpanamankeldy/Documents/slidemate-westlake/tools/research_execution.py')
env = runtime['private_environment']()
os.environ.update(env)
source = env['SLIDEMATE_SOURCE_ADDRESS']
class BoundHTTPSHandler(urlrequest.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(lambda host, **kw: http.client.HTTPSConnection(host, source_address=(source, 0), **kw), req)
urlrequest.install_opener(urlrequest.build_opener(BoundHTTPSHandler()))
request = Request(provider['base_url'].rstrip('/')+'/models', headers={'Authorization': 'Bearer '+key})
try:
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
except HTTPError as exc:
    print('Model discovery HTTP status:', exc.code)
    raise SystemExit(2)
except URLError as exc:
    print('Model discovery connection failed:', type(exc.reason).__name__)
    raise SystemExit(2)
ids = [row.get('id') for row in payload.get('data', [])]
print('Configured model listed:', provider['model'] in ids)
print('GLM model IDs:', [value for value in ids if isinstance(value, str) and 'glm' in value.lower()])
