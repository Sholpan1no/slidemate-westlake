"""Bootstrap a local workspace without inheriting operator credentials."""
import argparse
import json
import os
from pathlib import Path
import secrets

from ...paths import PROJECT_ROOT
from ..config import WEB_ROOT

STUDENT_PASSWORD = 'DEMO2026'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8784)
    parser.add_argument('--data-dir', type=Path,
                        default=Path.home() / '.local/share/slidemate-demo')
    parser.add_argument('--mock-events', action='store_true',
                        help='Seed explicitly fictional teacher-dashboard activity')
    parser.add_argument('--provider-config', type=Path, help='Explicit private shared-provider configuration')
    args = parser.parse_args(argv)
    private = args.data_dir.expanduser().resolve()
    if private.is_relative_to(PROJECT_ROOT) or private.is_relative_to(WEB_ROOT):
        parser.error('--data-dir must be outside the repository and web root')
    private.mkdir(parents=True, exist_ok=True, mode=0o700)
    access = private / 'demo-access.json'
    if not access.exists():
        credentials = {'student_password': STUDENT_PASSWORD,
                       'teacher_password': secrets.token_urlsafe(20)}
        descriptor = os.open(access, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(credentials, stream)
    credentials = json.loads(access.read_text(encoding='utf-8'))
    if credentials.get('student_password') != STUDENT_PASSWORD:
        credentials['student_password'] = STUDENT_PASSWORD
        access.write_text(json.dumps(credentials), encoding='utf-8')
        os.chmod(access, 0o600)
    for key in ('OPENAI_API_KEY', 'OPENAI_API_BASE', 'TEACHER_PASSWORD',
                'UNIVERSITY_PUBLIC_ORIGIN', 'LEARNING_STUDY_APPROVAL', 'LEARNING_STUDY_INFO'):
        os.environ.pop(key, None)
    os.environ.pop('SLIDEMATE_APP_API_KIND', None)
    os.environ.pop('OPENAI_MODEL', None)
    provider_config = args.provider_config.expanduser().resolve() if args.provider_config else private / 'provider.json'
    if provider_config.is_relative_to(PROJECT_ROOT) or provider_config.is_relative_to(WEB_ROOT):
        parser.error('--provider-config must be outside the repository and web root')
    os.environ.update(HOST='127.0.0.1', PORT=str(args.port),
                      PPT_CONFIG_PATH=str(provider_config),
                      PPT_WEB_ROOT=str(WEB_ROOT), PPT_DECK='deck.html',
                      PPT_DECK_ID='slidemate-demo', PPT_AI_MODE='operator',
                      ALLOWED_HOSTS='localhost,127.0.0.1,::1',
                      ALLOWED_NETWORKS='127.0.0.0/8,::1/128',
                      CLASSROOM_DATA_DIR=str(private / 'classroom'),
                      WORKSPACE_AUTH_DB=str(private / 'accounts.sqlite3'))
    # Imports follow configuration: server settings are cached on first import.
    from ..auth import Accounts
    from ..teaching import Teaching
    accounts = Accounts(private / 'accounts.sqlite3')
    accounts.seed_local_demo(credentials['teacher_password'])
    Teaching(accounts, WEB_ROOT).seed(mock=args.mock_events)
    print(f'Local demo student: DEMO2026 / {STUDENT_PASSWORD}. '
          f'The teacher password is in {access}', flush=True)
    print('AI uses the private server provider configuration; no model call occurs at startup.', flush=True)
    from ..server.app import main as serve
    serve()


if __name__ == '__main__':
    main()
