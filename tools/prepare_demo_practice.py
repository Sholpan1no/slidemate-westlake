"""Prepare persistent practice drafts with the configured live provider; never publish."""
import argparse
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path.home() / '.local/share/slidemate-demo')
    parser.add_argument('--all', action='store_true', help='Prepare all 20 imported lectures (uses model quota)')
    parser.add_argument('--timeout', type=int, default=180, help='Per model request timeout in seconds (30-600)')
    args = parser.parse_args()
    private = args.data_dir.expanduser().resolve()
    if not 30 <= args.timeout <= 600:
        parser.error('--timeout must be between 30 and 600 seconds')
    os.environ.update(PPT_CONFIG_PATH=str(private / 'provider.json'), PPT_AI_MODE='operator',
                      SLIDEMATE_APP_TIMEOUT_SECONDS=str(args.timeout))
    from slidemate.app.auth import Accounts
    from slidemate.app.config import WEB_ROOT
    from slidemate.app.teaching import Teaching
    from slidemate.app.practice.adapters import operator_provider
    from slidemate.app.practice.lecture import LecturePractice
    from slidemate.core.errors import CoreError
    from slidemate.llm.base import ProviderError
    accounts = Accounts(private / 'accounts.sqlite3')
    teaching = Teaching(accounts, WEB_ROOT)
    service = LecturePractice(accounts, teaching)
    provider = operator_provider()
    teacher = {'id': '202400000', 'is_teacher': True}
    courses = [c for c in teaching.catalog(teacher['id']) if c['id'].startswith('corpus-')]
    courses.sort(key=lambda c: (not c['id'].endswith('list-01-5f80684e5b'), c['id']))
    if not courses:
        parser.error('Import the lecture corpus first.')
    failed = 0
    for course in courses if args.all else courses[:1]:
        for lecture in course['lectures']:
            scope = dict(course=course['id'], lecture=lecture['id'], language='en')
            def action(name, **data):
                return service.action(teacher, dict(scope, action=name, **data), provider)
            print('Preparing:', course['title'], flush=True)
            try:
                state = action('review')
                if state['stale'] or not state['draft']:
                    try:
                        state = action('curate', version=state['version'])
                    except ProviderError as exc:
                        if exc.kind != 'truncated':
                            raise
                        print('Curator reached the provider output limit; retrying this lecture with one focused concept.', flush=True)
                        state = action('curate', version=state['version'], compact=True)
                for concept in state['draft']['catalog']['concepts']:
                    if any(i['concept_id'] == concept['id'] for i in state['draft']['items']):
                        continue
                    state = action('draft', version=state['version'], concept=concept['id'])
                items = state['draft']['items']
                print(f'Saved {len(items)} drafts; {sum(i.get("included") is True for i in items)} passed checks. Instructor review required.', flush=True)
            except (CoreError, ProviderError) as exc:
                failed += 1
                details = []
                for name in ('kind', 'status', 'attempts'):
                    value = getattr(exc, name, None)
                    if value is not None:
                        details.append(f'{name}={value}')
                print('Preparation failed:', type(exc).__name__, ', '.join(details) or 'no provider metadata',
                      'Saved work retained; no questions published.', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
