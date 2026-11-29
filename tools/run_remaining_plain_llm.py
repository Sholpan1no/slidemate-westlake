#!/usr/bin/env python3
"""Run a configured Plain LLM lecture batch sequentially and archive each run."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / 'experiments' / 'configs'
RESULTS = ROOT / 'results'
MANIFEST = ROOT / 'artifacts' / 'plain-llm-list-20261127' / 'manifest.json'
TEMPLATE = CONFIG_DIR / 'plain_llm_waterloo_deeplearning_104.json'
BATCH_ID = 'remaining-nine-20261127'
LECTURES = (
    ('The_Evolving_Universe.pdf', 'the_evolving_universe'),
    ('hci_edinburgh.pdf', 'hci_edinburgh'),
    ('Computational_Social_Science.pdf', 'computational_social_science'),
    ('Introduction_to_Linguistics.pdf', 'introduction_to_linguistics'),
    ('lecture08a_EPFL.pdf', 'lecture08a_epfl'),
    ('Lecture13_GLY102.pdf', 'lecture13_gly102'),
    ('Stanford—CS106A_Programming_Methodology.pdf', 'stanford_cs106a'),
    ('University_Texas_at_Austin—General_Chemistry.pdf', 'utexas_general_chemistry'),
    ('MIT—Introduction_to_international_relations.pdf', 'mit_international_relations'),
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    corpus = json.loads(MANIFEST.read_text(encoding='utf-8'))
    by_name = {entry['source_filename']: entry for entry in corpus['lectures']}
    if len(by_name) != len(corpus['lectures']):
        raise ValueError('Duplicate source filename in frozen corpus')
    template = json.loads(TEMPLATE.read_text(encoding='utf-8'))
    planned = []
    for filename, slug in LECTURES:
        entry = by_name[filename]
        pdf = Path(entry['source_pdf_path'])
        deck = ROOT / entry['deck_path']
        if not pdf.is_file() or sha(pdf) != entry['source_sha256']:
            raise ValueError(f'Frozen source PDF missing or changed: {filename}')
        if not deck.is_file() or sha(deck) != entry['deck_sha256']:
            raise ValueError(f'Frozen deck missing or changed: {filename}')
        config = dict(template)
        config['name'] = f'plain_llm_{slug}_104'
        config['description'] = f'{filename} only; 104 Plain LLM questions in batches of ten.'
        config['lectures'] = ['../../' + entry['deck_path'].removesuffix('/deck.json')]
        path = CONFIG_DIR / f'{config["name"]}.json'
        if path.exists():
            if json.loads(path.read_text(encoding='utf-8')) != config:
                raise ValueError(f'Existing config differs; refusing to overwrite: {path}')
        else:
            path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        planned.append((entry['lecture_id'], path))
    return planned


def complete(run_dir, lecture_id):
    manifest_path = run_dir / 'manifest.json'
    if not manifest_path.exists():
        return False
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('status') != 'complete' or manifest.get('items_total') != 104 or manifest.get('items_failed'):
        return False
    return subprocess.run([sys.executable, str(ROOT / 'tools' / 'check_plain_llm_run.py'),
                           str(run_dir), '--lectures', '1', '--questions-per-lecture', '104'],
                          cwd=ROOT, stdout=subprocess.DEVNULL).returncode == 0 and any(
        json.loads(line).get('deck_id') == lecture_id
        for line in (run_dir / 'items.main.jsonl').read_text(encoding='utf-8').splitlines()[:1])


def archive(run_dir):
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'archive_plain_llm_user_runs.py'), str(run_dir)],
                   cwd=ROOT, check=True)


def run_one(index, lecture_id, config_path, *, total):
    run_root = RESULTS / json.loads(config_path.read_text(encoding='utf-8'))['name']
    prefix = f'{BATCH_ID}-{index:02d}'
    for run_dir in sorted(run_root.glob(prefix + '-a*')):
        if complete(run_dir, lecture_id):
            archive(run_dir)
            print(f'[{index}/{total}] already complete and archived: {lecture_id}', flush=True)
            return
    attempt = 1
    while (run_root / f'{prefix}-a{attempt}').exists():
        candidate = run_root / f'{prefix}-a{attempt}'
        if not (candidate / 'units.main.jsonl').exists():
            calls = candidate / 'calls.main.jsonl'
            if calls.exists() and calls.stat().st_size:
                attempt += 1  # keep partial model calls separate from a fresh attempt
                continue
            break
        units = [json.loads(line) for line in (candidate / 'units.main.jsonl').read_text(encoding='utf-8').splitlines()]
        if any(u.get('error') for u in units):
            if (candidate / 'manifest.json').exists():
                archive(candidate)
            attempt += 1  # a failed unit needs a fresh run, not CLI resume
        else:
            break
    run_id = f'{prefix}-a{attempt}'
    run_dir = run_root / run_id
    print(f'[{index}/{total}] generating {lecture_id} -> {run_id}', flush=True)
    command = [sys.executable, str(ROOT / 'tools' / 'research_execution.py'), sys.executable,
               '-m', 'slidemate', 'run', '--config', str(config_path), '--run-id', run_id, '--store-text']
    result = subprocess.run(command, cwd=ROOT)
    if (run_dir / 'manifest.json').exists():
        archive(run_dir)
    if result.returncode or not complete(run_dir, lecture_id):
        raise RuntimeError(f'{lecture_id} failed or has fewer than 104 valid questions; inspect {run_dir}')
    print(f'[{index}/{total}] verified and archived: {run_dir}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Prepare configs and verify inputs without model calls')
    args = parser.parse_args()
    planned = prepare()
    total = len(planned)
    for index, (lecture_id, config_path) in enumerate(planned, 1):
        print(f'[{index}/{total}] {lecture_id}: {config_path.relative_to(ROOT)}', flush=True)
        if not args.check:
            run_one(index, lecture_id, config_path, total=total)
    print('All requested lectures verified and archived.' if not args.check else 'Inputs and configs verified.')


if __name__ == '__main__':
    main()
