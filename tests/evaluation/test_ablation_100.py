"""Synthetic contract tests for the matched ablation grader and scorer."""
import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


def load(name):
    path = ROOT / 'tools' / 'eval_pilot' / f'{name}.py'
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ablation_form_contract_and_quotes():
    judge = load('judge_ablation_100')
    raw = ('{"bloom_apply_plus":true,"target_bloom_met":null,'
           '"grounded_in_lecture":true,"has_exact_quote":true,'
           '"diagnostic_value":2,"is_open_ended":true,'
           '"evidence_quote":"The variable determines the test.",'
           '"brief_reason":"It tests a specific choice."}')
    assert judge.parse(raw)['diagnostic_value'] == 2
    context = judge.normalized('THE VARIABLE, determines the test.')
    assert judge.quote_found('The variable determines the test.', context)
    assert judge.quote_found('c = λ υ', judge.normalized('The slide gives c = λ υ.'))
    assert not judge.quote_found('An invented result', context)
    with pytest.raises(ValueError):
        judge.parse(raw.replace('"diagnostic_value":2', '"diagnostic_value":true'))


def test_ablation_rates_exclude_failed_slot_from_quality_denominator():
    score = load('score_ablation_100')
    form = {'bloom_apply_plus': True, 'grounded_in_lecture': True,
            'has_exact_quote': True, 'diagnostic_value': 2, 'is_open_ended': True}
    actual = score.rates([form, None])
    assert actual == {
        'bloom_apply_plus_pct': 100,
        'grounded_in_lecture_pct': 100,
        'has_exact_quote_pct': 100,
        'diagnostic_value_mean': 2,
        'diagnostic_value_2_pct': 100,
        'is_open_ended_pct': 100,
    }
