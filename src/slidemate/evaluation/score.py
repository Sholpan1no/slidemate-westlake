"""Compute rubric scores in code, independently of model numeric opinions."""
from collections import Counter
import json
from pathlib import Path

from . import rubric
from .schema import (FormRecord, Item, ScoredItem, read_jsonl, resolve_path,
                     sha256_file, write_json, write_jsonl)
from .verify import LectureEvidence


def dimension_score(form, check_ids):
    failed = [rubric.SEVERITY[check] for check in check_ids if form[check]['answer'] == 'no']
    if 'critical' in failed:
        return -2
    if 'major' in failed:
        return -1
    return 2 - min(2, failed.count('minor'))


def score_item(item, record, evidence=None):
    identity = dict(item_id=item.item_id, system=item.system, lecture_id=item.lecture_id, slot=item.slot)
    empty = dict(supported=None, contradicted=None, sup_unverified=False, con_unverified=False,
                 quotes=[], scores=None, composite=None, bloom_level=None, apply_plus=None, failed_checks=[])
    if item.state == 'excluded':
        return ScoredItem(**identity, state='excluded', **empty)
    if item.state == 'failed':
        values = rubric.FAILED_SLOT
        scores = {dim: values['dimension_score'] for dim in rubric.DIMENSIONS}
        empty.update(supported=values['supported'], contradicted=values['contradicted'], scores=scores,
                     composite=sum(scores.values()), bloom_level=values['bloom_level'], apply_plus=values['apply_plus'])
        return ScoredItem(**identity, state='failed', **empty)
    if item.state != 'ok':
        raise ValueError(f'{item.item_id}: unknown item state {item.state!r}')
    if record is None or record.status == 'judge_failed':
        return ScoredItem(**identity, state='judge_failed', **empty)
    if record.status != 'ok' or not isinstance(record.form, dict):
        raise ValueError(f'{item.item_id}: invalid form record')
    if evidence is None:
        raise ValueError(f'{item.item_id}: missing lecture evidence')
    form = record.form
    quotes = []
    verified = {}
    for check, required_answer in [('G1', 'yes'), ('G2', 'no')]:
        check_quotes = form[check]['quotes'] if form[check]['answer'] == required_answer else []
        results = []
        for quote in check_quotes:
            valid, tier = evidence.verify(quote)
            results.append(valid)
            quotes.append({'check': check, 'quote': quote, 'verified': valid, 'tier': tier})
        verified[check] = bool(results) and all(results)
    supported = form['G1']['answer'] == 'yes' and verified['G1']
    contradicted = form['G2']['answer'] == 'no' and verified['G2']
    scores = {dim: dimension_score(form, checks) for dim, checks in rubric.DIMENSIONS.items()}
    return ScoredItem(**identity, state='ok', supported=supported, contradicted=contradicted,
                      sup_unverified=form['G1']['answer'] == 'yes' and not supported,
                      con_unverified=form['G2']['answer'] == 'no' and not contradicted,
                      quotes=quotes, scores=scores, composite=sum(scores.values()),
                      bloom_level=form['BLOOM']['level'], apply_plus=form['BLOOM']['level'] in rubric.APPLY_PLUS,
                      failed_checks=[check for check in rubric.CHECK_IDS if form[check]['answer'] == 'no'])


def score(config_path, items_path, lectures_path, forms_path, out, *, root=None):
    from .corpus import load_lecture_texts

    config_path, items_path, lectures_path, forms_path, out = [
        resolve_path(path, root) for path in (config_path, items_path, lectures_path, forms_path, out)]
    config = json.loads(config_path.read_text(encoding='utf-8'))
    items = read_jsonl(items_path, Item)
    if len({item.item_id for item in items}) != len(items):
        raise ValueError('items.jsonl contains duplicate item_id values')
    latest = {record.item_id: record for record in read_jsonl(forms_path, FormRecord)}
    texts = load_lecture_texts(lectures_path, root=root, max_lecture_chars=config.get('max_lecture_chars', 60000))
    evidence = {lecture_id: LectureEvidence.from_text(text) for lecture_id, text in texts.items()}
    for item in items:
        if item.lecture_id not in evidence:
            raise ValueError(f'{item.item_id}: lecture missing from lectures.jsonl')
    scored = [score_item(item, latest.get(item.item_id), evidence[item.lecture_id])
              for item in sorted(items, key=lambda row: row.item_id)]
    counts = Counter(row.state for row in scored)
    manifest = {'config_sha256': sha256_file(config_path), 'items_sha256': sha256_file(items_path),
                'lectures_sha256': sha256_file(lectures_path), 'forms_sha256': sha256_file(forms_path),
                'rubric_sha256': rubric.rubric_sha256(),
                'counts': {state: counts[state] for state in ('ok', 'failed', 'excluded', 'judge_failed')}}
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / 'scored.jsonl', scored)
    write_json(out / 'manifest.score.json', manifest)
    return scored
