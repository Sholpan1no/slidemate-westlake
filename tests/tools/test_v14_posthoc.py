"""Offline tests for the post-generation v14 selection contract."""
from types import SimpleNamespace

from tools.v14_posthoc import review, select


def task(tid, question):
    return {'status': 'ok', 'task': {'id': tid, 'question': question, 'stimulus': ''}}


def allocation(*ids):
    return {'slots': [{'slot_index': i, 'task_id': tid} for i, tid in enumerate(ids)]}


def reviews(*ids, failed=()):
    return [{'id': tid, 'passed': tid not in failed} for tid in ids]


def test_slot_order_keeps_late_concept_even_when_bank_order_differs():
    items = [task('early', 'Explain the phase gradient and particle current.'),
             task('late', 'Contrast first sound with second sound.')]
    selected, record = select(items, allocation('late', 'early'), reviews('early', 'late'), 2)
    assert [t['id'] for t in selected] == ['late', 'early']
    assert record['shortfall'] == 0


def test_number_changed_near_duplicate_is_dropped():
    items = [task('a', 'Compute the first sound speed when K is 200 and rho is 5.'),
             task('b', 'Compute the first sound speed when K is 300 and rho is 5.')]
    selected, record = select(items, allocation('a', 'b'), reviews('a', 'b'), 2)
    assert [t['id'] for t in selected] == ['a']
    assert record['dropped'] == [{'id': 'b', 'reason': 'near_dup', 'same_as': 'a'}]


def test_failed_review_is_dropped_without_replacement_call():
    items = [task('a', 'Explain phase dynamics.'), task('b', 'Contrast phase and amplitude.')]
    selected, record = select(items, allocation('a', 'b'), reviews('a', 'b', failed=('a',)), 1)
    assert [t['id'] for t in selected] == ['b']
    assert record['dropped'] == [{'id': 'a', 'reason': 'review_failed'}]


def test_review_error_is_recorded_after_one_call(monkeypatch):
    from tools import v14_posthoc
    monkeypatch.setattr(v14_posthoc, 'concept_slides', lambda deck, concept: ())
    monkeypatch.setattr(v14_posthoc.critic, 'build_request', lambda *args, **kwargs: object())
    calls = []

    class Provider:
        def complete(self, request):
            calls.append(request)
            raise RuntimeError('failed verdict')

    outcome = review([SimpleNamespace(task=SimpleNamespace(id='a', bloom='apply'))],
        {'slots': [{'slot_index': 0, 'task_id': 'a', 'concept_id': 'c1'}]},
        SimpleNamespace(concepts=[SimpleNamespace(id='c1')]), SimpleNamespace(language='en'),
        Provider(), SimpleNamespace(use_images=False, max_images=0), None, None)
    assert len(calls) == 1
    assert outcome[0]['passed'] is False
    assert outcome[0]['error']['type'] == 'RuntimeError'


def test_json_failure_retried_once_but_failed_verdict_not_retried(monkeypatch):
    from tools import v14_posthoc
    monkeypatch.setattr(v14_posthoc, 'concept_slides', lambda deck, concept: ())
    monkeypatch.setattr(v14_posthoc.critic, 'build_request', lambda *args, **kwargs: object())
    good = '{"bloom_ok":true,"own_words_ok":true,"diagnostic_ok":true,"grounded_ok":true,"feedback":"ok"}'
    failed = '{"bloom_ok":false,"own_words_ok":true,"diagnostic_ok":true,"grounded_ok":true,"feedback":"wrong level"}'
    items = [SimpleNamespace(task=SimpleNamespace(id='a', bloom='apply')),
             SimpleNamespace(task=SimpleNamespace(id='b', bloom='apply'))]
    slots = {'slots': [{'slot_index': i, 'task_id': tid, 'concept_id': 'c1'}
                       for i, tid in enumerate(('a', 'b'))]}
    outputs = iter(('not JSON', good, failed))
    calls = []

    class Provider:
        def complete(self, request):
            calls.append(request)
            return SimpleNamespace(text=next(outputs))

    rows = review(items, slots, SimpleNamespace(concepts=[SimpleNamespace(id='c1')]),
                  SimpleNamespace(language='en'), Provider(),
                  SimpleNamespace(use_images=False, max_images=0), None, None)
    assert len(calls) == 3
    assert [(row['passed'], row['attempts']) for row in rows] == [(True, 2), (False, 1)]


def test_shortfall_is_reported_without_refill():
    items = [task('a', 'Explain phase dynamics.'), task('b', 'Explain phase dynamics.')]
    selected, record = select(items, allocation('a', 'b'), reviews('a', 'b'), 2)
    assert len(selected) == 1
    assert record['shortfall'] == 1
    assert record['dropped'] == [{'id': 'b', 'reason': 'exact_dup', 'same_as': 'a'}]
