#!/usr/bin/env python3
"""Run a research command with private credentials and a host-scoped HPC proxy bypass."""
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import subprocess
import sys
import urllib.request

HPC_HOST = 'hpc-api.westlake.edu.cn'


def check_hpc_network(env):
    """Check the exact direct route used by the research provider; no model request."""
    source = env.get('SLIDEMATE_SOURCE_ADDRESS')
    if not source:
        raise SystemExit('HPC network check failed: en0 has no IPv4 address. Connect the campus network and retry.')
    try:
        addresses = socket.getaddrinfo(HPC_HOST, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SystemExit(f'HPC network check failed: DNS cannot resolve {HPC_HOST} ({type(exc).__name__}). Check the campus network/VPN DNS.') from None
    errors = []
    for family, socktype, proto, _, target in addresses:
        if family != socket.AF_INET:
            continue
        try:
            with socket.socket(family, socktype, proto) as raw:
                raw.settimeout(8)
                raw.bind((source, 0))
                raw.connect(target)
                with ssl.create_default_context().wrap_socket(raw, server_hostname=HPC_HOST):
                    print(f'HPC route OK: {HPC_HOST} via en0 ({source}); no model call made.', flush=True)
                    return
        except OSError as exc:
            errors.append(type(exc).__name__)
    raise SystemExit('HPC network check failed: direct TLS via en0 is unavailable '
                     f'({", ".join(sorted(set(errors))) or "no IPv4 route"}). Disconnect the tunnel that intercepts campus traffic, '
                     'or restore the campus VPN route, then rerun the check.')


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
    # The local VPN routes the campus API through a tunnel that drops TLS.
    # Bind outbound API sockets to the campus interface when it is available.
    if sys.platform == 'darwin':
        probe = subprocess.run(['ipconfig', 'getifaddr', 'en0'], text=True, capture_output=True)
        address = probe.stdout.strip() if probe.returncode == 0 else ''
        if not address:
            fallback = subprocess.run(['ifconfig', 'en0'], text=True, capture_output=True)
            match = re.search(r'^\s*inet (\d+\.\d+\.\d+\.\d+)\b', fallback.stdout, re.MULTILINE)
            address = match.group(1) if match else ''
        if address:
            env['SLIDEMATE_SOURCE_ADDRESS'] = address
    root = Path(__file__).resolve().parents[1]
    env['PYTHONPATH'] = str(root / 'src') + os.pathsep + env.get('PYTHONPATH', '')
    return env


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('Usage: research_execution.py [--check-hpc-network] COMMAND [ARGS ...]')
    environment = private_environment()
    if sys.argv[1] == '--check-hpc-network':
        check_hpc_network(environment)
        if len(sys.argv) == 2:
            raise SystemExit(0)
        command = sys.argv[2:]
    else:
        command = sys.argv[1:]
    raise SystemExit(subprocess.call(command, env=environment, cwd=Path(__file__).resolve().parents[1]))
