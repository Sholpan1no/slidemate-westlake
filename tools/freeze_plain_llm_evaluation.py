#!/usr/bin/env python3
"""Freeze the twenty complete user Plain LLM runs into an evaluation folder."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'results' / 'plain_llm_user_archive'
TARGET = ROOT / 'results' / 'plain_llm_evaluation_frozen_20261128'
CORPUS = ROOT / 'artifacts' / 'plain-llm-list-20261127' / 'manifest.json'
PROMPT = ROOT / 'src' / 'slidemate' / 'core' / 'prompts' / 'prompt_plainLLM.txt'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def verify_frozen(path):
    checks = path / 'SHA256SUMS.txt'
    if not checks.is_file():
        raise ValueError(f'Frozen folder has no checksums: {path}')
    for line in checks.read_text(encoding='utf-8').splitlines():
        expected, relative = line.split('  ', 1)
        file = path / relative
        if not file.is_file() or sha(file) != expected:
            raise ValueError(f'Frozen file missing or changed: {file}')
    index = json.loads((path / 'index.json').read_text(encoding='utf-8'))
    if len(index['lectures']) != 20 or sum(x['questions'] for x in index['lectures']) != 2080:
        raise ValueError('Frozen index is not 20 × 104')
    return index


def main():
    if TARGET.exists():
        index = verify_frozen(TARGET)
        print(json.dumps({'folder': str(TARGET), 'lectures': len(index['lectures']),
                          'questions': 2080, 'status': 'already_verified'}, ensure_ascii=False))
        return
    archive = json.loads((SOURCE / 'index.json').read_text(encoding='utf-8'))
    corpus = json.loads(CORPUS.read_text(encoding='utf-8'))
    expected_ids = {entry['lecture_id'] for entry in corpus['lectures']}
    prompt_sha = sha(PROMPT)
    selected = {}
    for key, record in archive['runs'].items():
        if record['ready_for_question_evaluation']:
            lecture_id = record['lecture_id']
            if lecture_id in selected:
                raise ValueError(f'Multiple ready user runs for {lecture_id}; select one explicitly')
            selected[lecture_id] = (key, record)
    if len(expected_ids) != 20 or set(selected) != expected_ids:
        raise ValueError(f'Expected 20 ready corpus lectures; missing {sorted(expected_ids - set(selected))}')
    staging = Path(tempfile.mkdtemp(prefix='.plain-llm-freeze-', dir=TARGET.parent))
    entries = []
    for entry in corpus['lectures']:
        lecture_id = entry['lecture_id']
        key, record = selected[lecture_id]
        source_run = SOURCE / record['snapshot']
        source_question = SOURCE / record['question_file']
        rows = jsonl(source_question)
        calls = jsonl(source_run / 'calls.main.jsonl')
        manifest = json.loads((source_run / 'manifest.json').read_text(encoding='utf-8'))
        config = json.loads((source_run / 'config.resolved.json').read_text(encoding='utf-8'))
        if (len(rows) != 104 or len({r['item_id'] for r in rows}) != 104 or
            any(r.get('status') != 'ok' or r.get('deck_id') != lecture_id or
                not r.get('task', {}).get('question') for r in rows)):
            raise ValueError(f'Invalid question rows for {lecture_id}')
        if (manifest.get('status') != 'complete' or manifest.get('items_total') != 104 or
            manifest.get('items_failed') or
            manifest.get('prompts', {}).get('baseline_plain', {}).get('sha256') != prompt_sha):
            raise ValueError(f'Invalid run manifest for {lecture_id}')
        if (config.get('pipeline') != 'baseline_authoring' or config.get('baselines') != ['plain_llm'] or
            config.get('params') != {'temperature': 0.0, 'top_p': 1.0, 'max_tokens': 12000, 'json_mode': False} or
            config.get('simulate', {}).get('questions_per_lecture') != 104 or
            config.get('prompts', {}).get('baseline_plain') != PROMPT.name):
            raise ValueError(f'Generation settings differ for {lecture_id}')
        if not calls or any(c.get('status') != 'ok' or c.get('prompt_sha') != prompt_sha or
                            (c['params'].get('temperature'), c['params'].get('top_p'), c['params'].get('max_tokens'))
                            != (0.0, 1.0, 12000) for c in calls):
            raise ValueError(f'Call log differs for {lecture_id}')
        run_copy = staging / 'runs' / lecture_id / source_run.name
        run_copy.mkdir(parents=True)
        for name, expected_hash in record['sha256'].items():
            original = source_run / name
            if not original.is_file() or sha(original) != expected_hash:
                raise ValueError(f'Archive copy changed: {original}')
            shutil.copy2(original, run_copy / name)
        question_copy = staging / 'questions' / f'{lecture_id}.jsonl'
        question_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_question, question_copy)
        if sha(question_copy) != sha(source_run / 'items.main.jsonl'):
            raise ValueError(f'Question copy differs for {lecture_id}')
        entries.append({'lecture_id': lecture_id, 'source_filename': entry['source_filename'],
                        'source_run': key, 'questions': 104, 'calls': len(calls),
                        'question_file': str(question_copy.relative_to(staging)),
                        'run_folder': str(run_copy.relative_to(staging)),
                        'deck_sha256': entry['deck_sha256'], 'source_sha256': entry['source_sha256']})
    index = {'schema': 1, 'purpose': 'question-only Plain LLM evaluation',
             'corpus_manifest_sha256': sha(CORPUS), 'prompt_file': PROMPT.name,
             'prompt_sha256': prompt_sha, 'lectures': entries}
    (staging / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    files = sorted(p for p in staging.rglob('*') if p.is_file())
    (staging / 'SHA256SUMS.txt').write_text(
        ''.join(f'{sha(file)}  {file.relative_to(staging)}\n' for file in files), encoding='utf-8')
    verify_frozen(staging)
    os.rename(staging, TARGET)
    print(json.dumps({'folder': str(TARGET), 'lectures': 20, 'questions': 2080,
                      'status': 'frozen'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
