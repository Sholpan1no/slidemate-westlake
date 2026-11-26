import json
from pathlib import Path

import pytest

from slidemate.experiments.frozen_judging import execute


def test_bounded_execution_resumes_without_replaying_completed_orders(tmp_path):
    fixture = Path(__file__).parents[1] / 'fixtures/frozen_preference/bundle.json'
    bundle = json.loads(fixture.read_text())
    path = tmp_path / 'orders.jsonl'
    calls = []

    def call(*args):
        calls.append(args)
        return {'preferred': 'tie', 'rationale': 'Synthetic test response'}

    first = execute(bundle, bundle['protocol']['judges'], path, call, max_new_orders=2)
    first_bytes = path.read_bytes()
    assert len(first) == len(calls) == 2
    resumed = execute(bundle, bundle['protocol']['judges'], path, call, max_new_orders=1)
    assert len(resumed) == len(calls) == 3
    assert path.read_bytes().startswith(first_bytes)
    with pytest.raises(ValueError, match='positive integer'):
        execute(bundle, bundle['protocol']['judges'], path, call, max_new_orders=0)
    assert len(calls) == 3


def test_failure_breaker_leaves_remaining_orders_unattempted(tmp_path):
    fixture = Path(__file__).parents[1] / 'fixtures/frozen_preference/bundle.json'
    bundle = json.loads(fixture.read_text())
    path = tmp_path / 'orders.jsonl'
    calls = []

    def fail(*args):
        calls.append(args)
        raise RuntimeError('Synthetic network failure')

    rows = execute(bundle, bundle['protocol']['judges'], path, fail, stop_after_failures=2)
    assert len(rows) == len(calls) == 2
    assert all(r['status'] == 'failed' for r in rows)
    assert len({r['pair_id'] for r in rows}) <= 2
