"""The first substantive judge record controls the corrected v1 analysis."""
import json
import runpy
from pathlib import Path


def test_select_forms_keeps_first_content_and_allows_transport_retry(tmp_path):
    module = runpy.run_path(str(Path(__file__).resolve().parents[2]
                                / 'tools/eval_pilot/reanalyze_v1.py'))
    source = tmp_path / 'forms.jsonl'
    rows = [
        {'item_id': 'plain_llm:synthetic:000', 'status': 'judge_failed', 'error_kind': 'transport'},
        {'item_id': 'plain_llm:synthetic:000', 'status': 'ok', 'error_kind': None},
        {'item_id': 'bloom_cot:synthetic:000', 'status': 'judge_failed', 'error_kind': 'invalid_form'},
        {'item_id': 'bloom_cot:synthetic:000', 'status': 'ok', 'error_kind': None},
        {'item_id': 'slidemate:synthetic:000', 'status': 'judge_failed', 'error_kind': 'truncated'},
        {'item_id': 'slidemate:synthetic:000', 'status': 'ok', 'error_kind': None},
    ]
    source.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    destination = tmp_path / 'selected.jsonl'
    manifest = module['select_forms'](source, destination)
    selected = {row['item_id']: row for row in map(json.loads, destination.read_text().splitlines())}
    assert manifest['statuses'] == {'ok': 1, 'judge_failed': 2}
    assert manifest['later_content_successes_excluded'] == 2
    assert selected['plain_llm:synthetic:000']['status'] == 'ok'
    assert selected['bloom_cot:synthetic:000']['error_kind'] == 'invalid_form'
    assert selected['slidemate:synthetic:000']['error_kind'] == 'truncated'
