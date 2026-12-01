from dataclasses import replace
from itertools import product
import json

import pytest

from slidemate.evaluation import rubric
from slidemate.evaluation.schema import FormRecord, Item, read_jsonl, write_jsonl
from slidemate.evaluation.score import dimension_score, score, score_item
from slidemate.evaluation.verify import LectureEvidence

TEXT = 'Synthetic matrices transform vectors in a finite dimensional space.'


def item(state='ok', slot=0):
    return Item(f'plain_llm:synthetic:{slot:03d}', 'plain_llm', 'synthetic', slot, state,
                'What transforms vectors?', '', [], {}, {})


def valid_form():
    form = {check: {'answer': 'yes', 'reason': ''} for check in rubric.CHECK_IDS}
    form['DIA3']['reason'] = 'Confusing vectors with scalars.'
    form.update(G1={'answer': 'yes', 'reason': '', 'quotes': [TEXT]},
                G2={'answer': 'yes', 'reason': '', 'quotes': []},
                BLOOM={'level': 'apply', 'operation': 'Apply a matrix.'})
    return form


def record(form=None):
    return FormRecord(item().item_id, 'ok', form or valid_form(), [], [], None, 1, 'mock-glm', 'synthetic-request-sha', None, 'fixed')


@pytest.mark.parametrize('dimension', tuple(rubric.DIMENSIONS))
@pytest.mark.parametrize('bits', list(product((False, True), repeat=4)))
def test_full_severity_truth_table(dimension, bits):
    form = valid_form()
    for check, failed in zip(rubric.DIMENSIONS[dimension], bits):
        form[check]['answer'] = 'no' if failed else 'yes'
    # Explicit table indexed by critical, major, first minor, second minor bits.
    table = (2, 1, 1, 0, -1, -1, -1, -1, -2, -2, -2, -2, -2, -2, -2, -2)
    index = sum(int(bit) * weight for bit, weight in zip(bits, (8, 4, 2, 1)))
    assert dimension_score(form, rubric.DIMENSIONS[dimension]) == table[index]


def test_verified_and_unverified_grounding_are_independent_of_scores():
    form = valid_form()
    form['G1']['quotes'] = ['A statement present only in the question.']
    form['G2'] = {'answer': 'no', 'reason': 'Conflict.', 'quotes': [TEXT]}
    result = score_item(item(), record(form), LectureEvidence.from_text(TEXT))
    assert result.supported is False and result.sup_unverified is True
    assert result.contradicted is True and result.con_unverified is False
    assert result.composite == 8
    assert result.quotes[0]['tier'] is None
    assert result.quotes[1]['tier'] == 1
    form['G2']['quotes'] = ['A fabricated quote not in the lecture.']
    result = score_item(item(), record(form), LectureEvidence.from_text(TEXT))
    assert result.contradicted is False and result.con_unverified is True


def test_failed_slot_has_worst_values():
    result = score_item(item('failed'), None)
    assert result.supported is False and result.contradicted is True
    assert result.scores == dict.fromkeys(rubric.DIMENSIONS, -2)
    assert result.composite == -8 and result.bloom_level is None and result.apply_plus is False


@pytest.mark.parametrize('state', ['excluded', 'ok'])
def test_unscored_rows_have_null_metrics(state):
    result = score_item(item(state), None)
    assert result.state == ('excluded' if state == 'excluded' else 'judge_failed')
    assert result.supported is result.contradicted is result.scores is result.composite is result.apply_plus is None


def test_failed_checks_follow_rubric_order():
    form = valid_form()
    form['DIA4']['answer'] = form['ANS1']['answer'] = 'no'
    result = score_item(item(), record(form), LectureEvidence.from_text(TEXT))
    assert result.failed_checks == ['ANS1', 'DIA4']
    assert result.scores['answerability'] == -2
    assert result.scores['diagnostic'] == 1


def test_score_latest_record_wins_and_output_is_byte_identical(tmp_path, monkeypatch):
    from slidemate.evaluation import corpus
    monkeypatch.setattr(corpus, 'load_lecture_texts', lambda *args, **kwargs: {'synthetic': TEXT})
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'max_lecture_chars': 60000}))
    items = tmp_path / 'items.jsonl'
    lectures = tmp_path / 'lectures.jsonl'
    forms = tmp_path / 'forms.jsonl'
    write_jsonl(items, [item(slot=1), item()])
    write_jsonl(lectures, [{'lecture_id': 'synthetic'}])
    bad = replace(record(), status='judge_failed', form=None, error_kind='invalid_form')
    write_jsonl(forms, [record(), bad])
    out = tmp_path / 'output'
    score(config, items, lectures, forms, out)
    initial = {path.name: path.read_bytes() for path in out.iterdir()}
    score(config, items, lectures, forms, out)
    assert initial == {path.name: path.read_bytes() for path in out.iterdir()}
    rows = read_jsonl(out / 'scored.jsonl')
    assert [row['slot'] for row in rows] == [0, 1]
    assert all(row['state'] == 'judge_failed' for row in rows)
