#!/usr/bin/env python3
"""Run chemistry-TexasA&M once for the user and archive the verified result."""
import argparse
import json
from pathlib import Path

import run_remaining_plain_llm as batch

LECTURE_ID = 'tamu-chem362-s20-lec10'
SOURCE_FILENAME = 'chemistry-TexasA&M.pdf'
CONFIG = batch.CONFIG_DIR / 'plain_llm_chemistry_texas_am_104.json'
batch.BATCH_ID = 'chemistry-user-20261128'


def check_inputs():
    corpus = json.loads(batch.MANIFEST.read_text(encoding='utf-8'))
    entry = next(x for x in corpus['lectures'] if x['source_filename'] == SOURCE_FILENAME)
    if entry['lecture_id'] != LECTURE_ID:
        raise ValueError('Chemistry lecture ID differs from frozen corpus')
    pdf = Path(entry['source_pdf_path'])
    deck = batch.ROOT / entry['deck_path']
    if not pdf.is_file() or batch.sha(pdf) != entry['source_sha256']:
        raise ValueError('Chemistry PDF missing or changed')
    if not deck.is_file() or batch.sha(deck) != entry['deck_sha256']:
        raise ValueError('Chemistry deck missing or changed')
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if config['lectures'] != ['../../' + entry['deck_path'].removesuffix('/deck.json')]:
        raise ValueError('Chemistry config points at a different lecture')
    template = json.loads(batch.TEMPLATE.read_text(encoding='utf-8'))
    runtime = lambda value: {k: v for k, v in value.items() if k not in ('name', 'description', 'lectures')}
    if runtime(config) != runtime(template):
        raise ValueError('Chemistry generation settings differ from the other lectures')
    print(f'Chemistry inputs verified: {LECTURE_ID}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate inputs without model calls')
    args = parser.parse_args()
    check_inputs()
    if not args.check:
        batch.run_one(1, LECTURE_ID, CONFIG, total=1)


if __name__ == '__main__':
    main()
