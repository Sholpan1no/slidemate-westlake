#!/usr/bin/env python3
"""Freeze all audited twenty sources with text and every rendered page; no model calls."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from slidemate.core.ingest.pdf import load_pdf
from slidemate.core.ingest import write_deck


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--corpus', type=Path, default=Path.home()/'Documents/slidemate-private-corpus-milestone')
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if args.output.exists():
        ap.error('Use a fresh directory to preserve frozen inputs')
    audit_path = args.corpus/'source-audit.json'
    audit = json.loads(audit_path.read_text())
    rows = audit['recommended_imports']
    if len(rows) != 20 or len({x['sha256'] for x in rows}) != 20 or len({x['lecture_id'] for x in rows}) != 20:
        raise ValueError('Expected twenty unique audited lecture sources')
    # Check all identities before writing anything.
    for row in rows:
        if sha(Path(row['local_pdf_path'])) != row['sha256']:
            raise ValueError(f"Source changed: {row['lecture_id']}")
    args.output.mkdir(parents=True)
    entries = []
    manifest = {'schema_version':'slidemate.table1.corpus.v1', 'status':'preparing',
                'audit_sha256':sha(audit_path), 'lecture_count':20, 'budget_per_lecture':5,
                'planned_slots_per_system':100, 'language':'en',
                'input_scope':'Full extracted text and all physical page images, identical inputs for controlled systems.',
                'source_only':True, 'existing_questions_or_instructor_answers_loaded':False,
                'lectures':entries}
    def save():
        (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    save()
    for row in rows:
        directory = args.output/row['lecture_id']
        deck = load_pdf(Path(row['local_pdf_path']), deck_id=row['lecture_id'],
                        output_dir=directory, render=True, language='en', title=row['title'],
                        max_px=1600, scale_cap=8)
        if len(deck.slides) != row['page_count'] or any(s.image is None for s in deck.slides):
            raise ValueError(f"Page completeness failed: {row['lecture_id']}")
        write_deck(deck, directory)
        images = [{'page':s.page, 'sha256':s.image.sha256, 'path':str(Path(s.image.path).relative_to(args.output))}
                  for s in deck.slides]
        entries.append({'lecture_id':row['lecture_id'], 'title':row['title'],
                        'source_pdf_path':row['local_pdf_path'], 'source_sha256':row['sha256'],
                        'source_url':row['source_url'], 'source_verification':row['source_verification'],
                        'usage_restrictions':row['usage_restrictions'], 'deck_path':str(directory/'deck.json'),
                        'deck_sha256':sha(directory/'deck.json'), 'pages':len(deck.slides),
                        'text_characters':deck.text_budget(), 'page_images':images,
                        'budget':5, 'semantic_coverage_review':'pending'})
        save()
        print(json.dumps({'prepared':row['lecture_id'], 'pages':len(deck.slides)}),flush=True)
    manifest['status']='prepared'
    manifest['physical_pages']=sum(x['pages'] for x in entries)
    save()
    print(json.dumps({'status':'prepared','manifest':str(args.output/'manifest.json'),'lectures':20,'slots':100}))


if __name__ == '__main__':
    main()
