#!/usr/bin/env python3
"""Import visually reviewed captures without manufacturing absent product answers.

All records, including structurally incomplete questions, remain in the archive.
This binds the import code, not the external product's generation, to Git.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from slidemate.experiments.pairing import digest, eligibility


def read_rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def validate_review(review, evidence):
    if review.get('visual_reviewed') is not True or not review.get('reviewer'):
        raise ValueError('Explicit visual review required')
    actual = [e['sha256'] for e in evidence['evidence']]
    if review.get('evidence_sha256') != actual:
        raise ValueError('Review is not bound to these captures')
    for e in evidence['evidence']:
        if hashlib.sha256(Path(e['capture_path']).read_bytes()).hexdigest() != e['sha256']:
            raise ValueError('Capture changed after review')
        if hashlib.sha256(Path(e['ocr_path']).read_bytes()).hexdigest() != e['ocr_sha256']:
            raise ValueError('OCR changed after review')
    if not isinstance(review.get('question'), str) or not review['question'].strip():
        raise ValueError('Question text required even when reference is absent')
    kind = review.get('kind')
    if kind not in ('mcq', 'multiple_select', 'open', 'cloze'):
        raise ValueError('Explicit captured question kind required')
    origin = review.get('reference_origin')
    reference = review.get('reference_answer')
    if reference is None:
        if origin != 'missing_product_reference':
            raise ValueError('Missing reference must stay explicitly missing')
    elif not isinstance(reference, str) or not reference.strip() or origin not in (
        'marked_correct_options', 'explicit_correct_answer', 'example_correct_answer', 'product_confirmed_completion'):
        raise ValueError('User answers cannot be promoted to product references')
    if kind in ('mcq', 'multiple_select'):
        options = review.get('options', [])
        if len(options) < 2 or len({o['id'] for o in options}) != len(options) or any(
            not o.get('text') or type(o.get('correct')) is not bool for o in options):
            raise ValueError('Complete displayed options and product correctness required')
        correct = [o['text'] for o in options if o['correct']]
        if not correct or kind == 'mcq' and len(correct) != 1:
            raise ValueError('Invalid marked option count')
        if reference != '\n'.join(correct) or origin != 'marked_correct_options':
            raise ValueError('Reference must preserve product-marked option text')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--evidence', type=Path, required=True)
    ap.add_argument('--reviews', type=Path, required=True)
    ap.add_argument('--inventory', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if args.output.exists():
        raise SystemExit('Preserve previous imports; select a new directory')
    from research_provenance import published_source
    code = published_source(ROOT)
    evidence = read_rows(args.evidence)
    reviews = json.loads(args.reviews.read_text())
    by_key = {(r['lecture_id'],r['ordinal']):r for r in reviews}
    expected = {(r['lecture_id'],r['source_question_ordinal']) for r in evidence}
    if len(by_key) != len(reviews) or set(by_key) != expected:
        raise ValueError('Exactly one review per captured question required')
    cells = json.loads(args.inventory.read_text())['strata']
    identities = {c['lecture_id']:{k:c[k] for k in ('lecture_id','revision','language','replicate')} for c in cells}
    candidates = []
    for e in evidence:
        lecture, ordinal = e['lecture_id'],e['source_question_ordinal']
        r = by_key[lecture,ordinal]
        validate_review(r,e)
        item = f'notebooklm-q{ordinal:02}'
        content = {'id':item,'kind':r['kind'],'question':r['question'],
                   'reference_answer':r['reference_answer'],'options':r.get('options',[])}
        acquisition = 'notebooklm-capture-set|' + e['capture_set']
        candidates.append({**identities[lecture], 'candidate_id':f'notebooklm|{lecture}|{item}',
            'item_id':item,'system':'notebooklm','run_id':e['capture_set'],'generation_id':acquisition,
            'content':content,'content_hash':digest(content),'structural_issues':eligibility(content),
            'provenance':{'acquisition':'external','acquisition_id':acquisition,
                'archive_hash':digest([x['sha256'] for row in evidence if row['lecture_id']==lecture for x in row['evidence']]),
                'goal_treatment':'mapping_only','generator_source_commit':None,'backend_identity':None,
                'generation_started_at':None,'generation_completed_at':None,'source_uploaded_bytes_verified':None,
                'exact_submitted_prompt':None,'accessed_at':None,'reference_origin':r['reference_origin'],
                'capture_evidence':e['evidence'],'transcription_review':r,
                'import_source_commit':code['commit'],'import_is_not_generation':True}})
    args.output.mkdir(parents=True, mode=0o700)
    for lecture in identities:
        directory = args.output/lecture/'archive'
        directory.mkdir(parents=True)
        (directory/'notebooklm.jsonl').write_text(''.join(json.dumps(c['content'],ensure_ascii=False)+'\n' for c in candidates if c['lecture_id']==lecture))
    (args.output/'candidates.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in candidates))
    report = {'status':'all_captures_imported_with_explicit_missingness','created_at_utc':datetime.now(timezone.utc).isoformat(),
        'counts_by_lecture':dict(Counter(c['lecture_id'] for c in candidates)),
        'total':len(candidates),'complete_references':sum(not c['structural_issues'] for c in candidates),
        'missing_product_references':sum('missing_reference_answer' in c['structural_issues'] for c in candidates),
        'qualified_human_review':False,'source_uploaded_bytes_verified':None,'provider_calls':0,
        'evidence_sha256':hashlib.sha256(args.evidence.read_bytes()).hexdigest(),
        'reviews_sha256':hashlib.sha256(args.reviews.read_bytes()).hexdigest(),'code_provenance':code}
    (args.output/'import-manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='code_provenance'}))


if __name__ == '__main__':
    main()
