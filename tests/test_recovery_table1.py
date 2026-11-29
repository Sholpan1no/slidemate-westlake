"""Regression checks for evidence-led Table 1 accounting, not model quality."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location('evaluate_recovery_table1', Path(__file__).parents[1] / 'tools/evaluate_recovery_table1.py')
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_semantic_clustering_is_independent_per_acquisition():
    rows = [{'ID': str(i), 'semantic_features': ['same-law', 'same-operation'], 'evidence': {}}
            for i in range(4)]
    key = [{'ID': str(i), 'system': 'a' if i < 2 else 'b'} for i in range(4)]
    assert module.cluster_assessments(rows, key) == 2
    assert rows[0]['semantic_cluster'] == rows[1]['semantic_cluster']
    assert rows[2]['semantic_cluster'] == rows[3]['semantic_cluster']
    assert rows[0]['semantic_cluster'] != rows[2]['semantic_cluster']


def fixture(tmp_path, *, answer='An erroneous source-supported assertion.'):
    records, key, annotations = [], [], []
    for i, system in enumerate(['slidemate', 'notebooklm'], 1):
        record = {'ID': f'Q{i:03}', 'question': 'Check this assertion.', 'stimulus': '',
                  'reference_answer': answer, 'options': [], 'requested_goal': None, 'requested_bloom': None}
        record['content_sha256'] = module.digest(record)
        records.append(record); key.append({'ID': record['ID'], 'system': system})
        annotations.append({'ID': record['ID'], 'content_sha256': record['content_sha256'],
            'premise_correct': True, 'answer_correct': False if answer else None,
            'answerable': True, 'goal_aligned': None, 'bloom_aligned': None,
            'semantic_cluster': 'C1', 'claims_complete': bool(answer),
            'claims': [{'text': answer, 'support': 'supported', 'source': 'PDF p1', 'reason': 'Quoted exactly; algebra nevertheless false.'}] if answer else [],
            'evidence': {'premise_correct': 'PDF p1: well-posed check', 'answer_correct': 'Symbolic counterexample',
                         'answerable': 'PDF p1 has all data', 'semantic_cluster': 'A3 frozen rubric'}})
    module.save(tmp_path / 'blind_questions.json', records)
    module.save(tmp_path / 'private_key.json', key)
    module.save(tmp_path / 'preparation_manifest.private.json', {'inputs': {}, 'pack_sha256': module.sha(tmp_path / 'blind_questions.json')})
    module.save(tmp_path / 'annotations.json', annotations)
    return SimpleNamespace(output=tmp_path, assessments=tmp_path / 'annotations.json'), annotations


def test_support_and_correctness_are_distinct(tmp_path):
    args, _ = fixture(tmp_path)
    module.evaluate(args)
    scores = {(r['system'], r['metric']): r for r in json.loads((tmp_path / 'table1_metrics.json').read_text())}
    assert scores['slidemate', 'Sup.']['value_percent'] == 100
    assert scores['slidemate', 'Corr.']['value_percent'] == 0
    assert scores['slidemate', 'NonRed.']['value_percent'] == 100
    assert scores['slidemate', 'Bloom']['value_percent'] is None


def test_missing_review_does_not_shrink_denominator(tmp_path):
    args, annotations = fixture(tmp_path)
    module.save(args.assessments, annotations[:1])
    module.evaluate(args)
    scores = json.loads((tmp_path / 'table1_metrics.json').read_text())
    score = next(r for r in scores if r['system'] == 'notebooklm' and r['metric'] == 'Ans.')
    assert score['denominator'] == 1
    assert score['value_percent'] is None


def test_missing_reference_cannot_be_invented(tmp_path):
    args, annotations = fixture(tmp_path, answer=None)
    annotations[1]['answer_correct'] = True
    module.save(args.assessments, annotations)
    with pytest.raises(ValueError, match='not captured'):
        module.evaluate(args)


def test_stale_annotation_is_rejected(tmp_path):
    args, annotations = fixture(tmp_path)
    annotations[0]['content_sha256'] = 'old content'
    module.save(args.assessments, annotations)
    with pytest.raises(ValueError, match='Stale'):
        module.evaluate(args)
