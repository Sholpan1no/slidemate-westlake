#!/usr/bin/env python3
"""Run a local research script with a process-only campus DNS binding.

Resolve the HPC address using the university DNS before invoking this command.
The URL, TLS SNI, certificate verification and credentials destination remain the
original hostname. This does not modify system DNS, hosts files, VPN or proxies.
"""
import argparse
import ipaddress
import os
from pathlib import Path
import runpy
import socket
import sys

from research_execution import private_environment

HOST = 'hpc-api.westlake.edu.cn'


def bound_resolver(original, address):
    address = str(ipaddress.ip_address(address))

    def resolve(host, *args, **kwargs):
        compare = host.decode('ascii') if isinstance(host, bytes) else host
        return original(address if compare == HOST else host, *args, **kwargs)

    return resolve


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--hpc-address', required=True, type=ipaddress.ip_address)
    ap.add_argument('script', type=Path)
    ap.add_argument('args', nargs=argparse.REMAINDER)
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[1]
    script = args.script.resolve()
    if not script.is_relative_to(root) or not script.is_file():
        raise SystemExit('Select an existing research script inside this checkout')
    os.environ.update(private_environment())
    socket.getaddrinfo = bound_resolver(socket.getaddrinfo, str(args.hpc_address))
    os.chdir(root)
    sys.path.insert(0, str(root/'src'))
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *args.args]
    runpy.run_path(str(script), run_name='__main__')


if __name__ == '__main__':
    main()
