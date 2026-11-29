#!/usr/bin/env python3
"""Preserve explicitly supplied user runs for later question-only evaluation."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'results' / 'plain_llm_user_archive'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def preserve(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if digest(source) != digest(target):
            raise ValueError(f'Archived file differs; refusing to overwrite: {target}')
    else:
        shutil.copy2(source, target)
    return digest(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dirs', nargs='+', type=Path, help='Only runs explicitly reported by the user')
    args = parser.parse_args()
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    index_path = ARCHIVE / 'index.json'
    index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {'schema': 1, 'runs': {}}
    for given in args.run_dirs:
        source = given.resolve(strict=True)
        if source.parent.parent != ROOT / 'results' or not source.parent.name.startswith('plain_llm_'):
            raise ValueError(f'Expected a direct Plain LLM run under results/: {source}')
        manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
        items = rows(source / 'items.main.jsonl')
        calls = rows(source / 'calls.main.jsonl')
        deck_ids = sorted({r.get('deck_id') for r in items})
        if len(deck_ids) != 1 or manifest.get('pipeline') != 'baseline_authoring':
            raise ValueError(f'Expected one Plain LLM lecture: {source}')
        key = f'{source.parent.name}/{source.name}'
        target_dir = ARCHIVE / 'runs' / source.parent.name / source.name
        hashes = {file.name: preserve(file, target_dir / file.name)
                  for file in sorted(source.iterdir()) if file.is_file()}
        question_count = sum(r.get('status') == 'ok' for r in items)
        ready = (manifest.get('status') == 'complete' and question_count == 104 and
                 len(items) == 104 and all(c.get('status') == 'ok' for c in calls))
        question_path = None
        if ready:
            question_file = ARCHIVE / 'questions' / deck_ids[0] / f'{source.name}.jsonl'
            preserve(source / 'items.main.jsonl', question_file)
            question_path = str(question_file.relative_to(ARCHIVE))
        index['runs'][key] = {'lecture_id': deck_ids[0], 'status': manifest.get('status'),
                              'ready_for_question_evaluation': ready, 'questions': question_count,
                              'calls': len(calls), 'source_run': str(source.relative_to(ROOT)),
                              'snapshot': str(target_dir.relative_to(ARCHIVE)),
                              'question_file': question_path, 'sha256': hashes}
    temp = ARCHIVE / 'index.json.tmp'
    temp.write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(index_path)
    print(json.dumps({'archive': str(ARCHIVE), 'runs': len(index['runs']),
                      'ready': sum(v['ready_for_question_evaluation'] for v in index['runs'].values())}, ensure_ascii=False))


if __name__ == '__main__':
    main()
