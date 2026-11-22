import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
from urllib.request import getproxies_environment, proxy_bypass_environment


def test_host_bypass_preserves_existing_macos_proxy_for_other_hosts(tmp_path):
    spec = importlib.util.spec_from_file_location('research_execution', Path(__file__).parents[2]/'tools/research_execution.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = tmp_path/'.config/slidemate/research-credentials.json'
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({'SLIDEMATE_API_KEY':'synthetic-test-value'}))
    config.chmod(0o600)
    with patch.object(module.Path, 'home', return_value=tmp_path), patch.object(module.os, 'environ', {}), patch.object(module.urllib.request, 'getproxies', return_value={'http':'127.0.0.1:7897','https':'http://127.0.0.1:7897'}):
        env = module.private_environment()
    with patch.dict('os.environ', env, clear=True):
        proxies = getproxies_environment()
    assert proxies['https'] == 'http://127.0.0.1:7897'
    assert proxy_bypass_environment('hpc-api.westlake.edu.cn', proxies)
    assert not proxy_bypass_environment('sub2api.westlakeagi.workers.dev', proxies)
