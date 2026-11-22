#!/usr/bin/env python3
"""Run a research command with private credentials and a host-scoped HPC proxy bypass."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import urllib.request


def private_environment():
    path = Path.home() / '.config/slidemate/research-credentials.json'
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise SystemExit('Private credentials file must have permissions 600')
    env = dict(os.environ)
    allowed = {'SLIDEMATE_API_KEY', 'SLIDEMATE_JUDGE_API_KEY', 'SLIDEMATE_JUDGE2_API_KEY',
               'SLIDEMATE_BASE_URL', 'SLIDEMATE_MODEL'}
    values = json.loads(path.read_text())
    env.update({k: v for k, v in values.items() if k in allowed and isinstance(v, str)})
    # macOS supplies host:port without a scheme; urllib otherwise treats the
    # HTTPS proxy as a TLS endpoint, although Clash expects HTTP CONNECT.
    for scheme, proxy in urllib.request.getproxies().items():
        if scheme in ('http', 'https'):
            env.setdefault(scheme + '_proxy', proxy if '://' in proxy else 'http://' + proxy)
    for name in ('no_proxy', 'NO_PROXY'):
        env[name] = ','.join(filter(None, (env.get(name, ''), 'hpc-api.westlake.edu.cn')))
    root = Path(__file__).resolve().parents[1]
    env['PYTHONPATH'] = str(root / 'src') + os.pathsep + env.get('PYTHONPATH', '')
    return env


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('Usage: research_execution.py COMMAND [ARGS ...]')
    raise SystemExit(subprocess.call(sys.argv[1:], env=private_environment(), cwd=Path(__file__).resolve().parents[1]))
