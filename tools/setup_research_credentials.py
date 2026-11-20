#!/usr/bin/env python3
"""Store research credentials privately outside the checkout, without echoing them."""
import getpass
import json
import os
from pathlib import Path


def main():
    path = Path.home() / '.config/slidemate/research-credentials.json'
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous = json.loads(path.read_text()) if path.exists() else {}
    values = dict(previous)
    for name, label in (
        ('SLIDEMATE_API_KEY', 'Westlake HPC key'),
        ('SLIDEMATE_JUDGE2_API_KEY', 'GPT-5.5 gateway key'),
    ):
        value = getpass.getpass(label + ' (input hidden; Enter keeps existing): ').strip()
        if value:
            values[name] = value
    if not values.get('SLIDEMATE_API_KEY'):
        raise SystemExit('HPC key is required; nothing saved.')
    values['SLIDEMATE_BASE_URL'] = 'https://hpc-api.westlake.edu.cn/v1'
    values['SLIDEMATE_MODEL'] = 'deepseek-flash'
    values['SLIDEMATE_JUDGE_API_KEY'] = values['SLIDEMATE_API_KEY']
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(values, stream)
        stream.write('\n')
    print('Private credentials saved outside repository. No API calls made.')


if __name__ == '__main__':
    main()
