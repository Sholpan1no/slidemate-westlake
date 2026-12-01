from dataclasses import replace
import hashlib
import json

import pytest

from slidemate.evaluation.aggregate import (METRICS, aggregate, comparisons, lecture_table,
                                           system_table, win_tie_loss)
from slidemate.evaluation.schema import ScoredItem, write_jsonl


def row(system, lecture, slot, supported, contradicted, apply_plus, scores, state='ok'):
    return ScoredItem(f'{system}:{lecture}:{slot:03d}', system, lecture, slot, state,
                      supported, contradicted, False, False, [],
                      dict(zip(('correctness', 'answerability', 'clarity', 'diagnostic'), scores)),
                      sum(scores), None if state == 'failed' else 'apply' if apply_plus else 'remember',
                      apply_plus, [])


def example():
    return [row('target', 'a', 0, True, False, True, (2, 1, 0, -1)),
            row('target', 'a', 1, False, True, False, (-2, -1, 2, 1)),
            row('target', 'b', 0, True, False, True, (2, 2, 2, 2)),
            row('base', 'a', 0, False, True, False, (-2, -2, -2, -2), 'failed'),
            row('base', 'b', 0, True, False, False, (0, 1, 2, -2)),
            row('base', 'b', 1, False, False, True, (1, 0, -1, 0)),
            row('base', 'b', 2, False, True, False, (2, 2, 2, 2))]


def test_hand_computed_every_column_and_equal_lecture_weights():
    lectures = lecture_table(example())
    indexed = {(r['system'], r['lecture_id']): r for r in lectures}
    expected = {('target', 'a'): (50, 50, 50, 0, 0, 1, 0),
                ('target', 'b'): (100, 0, 100, 2, 2, 2, 2),
                ('base', 'a'): (0, 100, 0, -2, -2, -2, -2),
                ('base', 'b'): (100 / 3, 100 / 3, 100 / 3, 1, 1, 1, 0)}
    for key, values in expected.items():
        assert [indexed[key][metric] for metric in METRICS] == pytest.approx(values)
    assert indexed['target', 'a']['n_scored'] == indexed['target', 'a']['n_ok'] == 2
    assert indexed['base', 'a']['n_failed'] == indexed['base', 'a']['bloom_counts']['failed'] == 1
    assert indexed['base', 'b']['bloom_counts']['remember'] == 2
    assert indexed['base', 'b']['bloom_counts']['apply'] == 1
    systems = {r['system']: r for r in system_table(lectures, seed=1)}
    assert [systems['target'][metric] for metric in METRICS] == pytest.approx((75, 25, 75, 1, 1, 1.5, 1))
    assert [systems['base'][metric] for metric in METRICS] == pytest.approx((100 / 6, 200 / 3, 100 / 6, -.5, -.5, -.5, -1))
    assert systems['target']['sup'] != pytest.approx(200 / 3)  # item-weighted result
    assert systems['target']['n_lectures_present'] == systems['target']['n_lectures_scored'] == 2
    assert systems['target']['n_slots'] == 3
    assert all('n_lectures' not in system for system in systems.values())
    assert systems['base']['n_scored'] == 4 and systems['base']['n_failed'] == 1
    assert all(r['complete'] for r in systems.values())
    for system in systems:
        for metric in METRICS:
            ci = systems[system][f'{metric}_ci']
            values = [indexed[system, lecture][metric] for lecture in ('a', 'b')]
            assert ci['n_boot'] == 10000 and ci['n'] == systems[system]['n_lectures_scored'] == 2
            assert ci['estimate'] == systems[system][metric]
            assert ci['low'] == pytest.approx(min(values))
            assert ci['high'] == pytest.approx(max(values))


def test_comparisons_signs_and_holm_none():
    result = comparisons(lecture_table(example()), target='target', baselines=['base'], seed=1)[0]
    assert result['n_lectures'] == 2
    expected = (175 / 3, -125 / 3, 175 / 3, 1.5, 1.5, 2, 2)
    assert [result['columns'][metric]['mean_diff'] for metric in METRICS] == pytest.approx(expected)
    assert all(result['columns'][metric]['k_better'] == 2 for metric in METRICS)
    for metric in METRICS:
        column = result['columns'][metric]
        assert column['p_holm'] >= column['wilcoxon_signed_rank']['p_two_sided']
    identical = [row('target', 'a', 0, True, False, True, (2, 2, 2, 2)),
                 row('base', 'a', 0, True, False, True, (2, 2, 2, 2))]
    same = comparisons(lecture_table(identical), target='target', baselines=['base'], seed=1)[0]
    assert all(column['p_holm'] is None for column in same['columns'].values())


def test_empty_lecture_metrics_and_usable_pairs():
    rows = example()
    empty = replace(rows[0], item_id='target:c:000', lecture_id='c', state='judge_failed',
                    supported=None, contradicted=None, apply_plus=None, scores=None, composite=None, bloom_level=None)
    rows += [empty, replace(rows[-1], item_id='base:c:000', lecture_id='c')]
    lectures = lecture_table(rows)
    unscored = next(r for r in lectures if r['system'] == 'target' and r['lecture_id'] == 'c')
    assert all(unscored[metric] is None for metric in METRICS)
    assert unscored['n_judge_failed'] == 1 and unscored['n_scored'] == 0
    target = next(r for r in system_table(lectures, seed=1) if r['system'] == 'target')
    assert target['complete'] is False and target['sup'] == 75
    assert target['n_lectures_present'] == 3 and target['n_lectures_scored'] == 2
    assert 'n_lectures' not in target
    assert all(target[f'{metric}_ci']['n'] == target['n_lectures_scored'] for metric in METRICS)
    result = comparisons(lectures, target='target', baselines=['base'], seed=1)
    assert result[0]['n_lectures'] == 2 and result[0]['lectures'] == ['a', 'b']


def test_absent_target_skips_comparisons():
    rows = [r for r in example() if r.system == 'base']
    assert comparisons(lecture_table(rows), target='target', baselines=['base'], seed=1) == []
    assert win_tie_loss(rows, target='target', baselines=['base'], seed=1) == []


def test_wtl_is_deterministic_and_pairs_shorter_length():
    rows = example()
    options = dict(target='target', baselines=['base'], seed=7)
    actual = win_tie_loss(rows, **options)
    assert actual == win_tie_loss(list(reversed(rows)), **options)
    assert actual[0]['n_lectures'] == 2
    assert sum(actual[0]['total'].values()) == 2
    assert actual[0]['lectures'][0] == {'lecture_id': 'a', 'wins': 1, 'ties': 0, 'losses': 0}
    base_b = sorted([r for r in rows if r.system == 'base' and r.lecture_id == 'b'],
                    key=lambda r: hashlib.sha256(f'7:b:base:{r.item_id}'.encode()).hexdigest())[0]
    outcome = 'ties' if base_b.composite == 8 else 'wins'
    assert actual[0]['lectures'][1][outcome] == 1


def test_aggregate_outputs_are_byte_identical(tmp_path):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'target': 'target', 'baselines': ['base'], 'seed': 1}))
    scored = tmp_path / 'scored.jsonl'
    write_jsonl(scored, example())
    out = tmp_path / 'result'
    aggregate(config, scored, out)
    first = {p.name: p.read_bytes() for p in out.iterdir()}
    aggregate(config, scored, out)
    assert first == {p.name: p.read_bytes() for p in out.iterdir()}
    assert set(first) == {'lecture_table.jsonl', 'lecture_table.csv', 'system_table.jsonl',
                          'system_table.csv', 'comparisons.json', 'wtl.json', 'summary.md'}


def test_system_with_no_scored_lectures_keeps_present_count():
    excluded = replace(example()[0], state='excluded', supported=None, contradicted=None,
                       apply_plus=None, scores=None, composite=None, bloom_level=None)
    target = system_table(lecture_table([excluded]), seed=1)[0]
    assert target['n_lectures_present'] == 1
    assert target['n_lectures_scored'] == 0
    assert 'n_lectures' not in target
    assert target['n_excluded'] == 1 and target['n_slots'] == 1
    for metric in METRICS:
        assert target[metric] is None
        assert target[f'{metric}_ci']['n'] == 0
        assert target[f'{metric}_ci']['estimate'] is None
