"""A parse failure must not become a successful experiment unit."""
import json

from tests.core.support import CURATOR_OK, ScriptedProvider
from tests.experiments.test_runner import config, make_run


def test_invalid_drafts_fail_unit_and_manifest(tmp_path):
    provider = ScriptedProvider({'curator': CURATOR_OK, 'questioner': {'tasks': []}})
    run = make_run(config(repeats=1, conditions={'full': {}}), tmp_path,
                   provider=provider, run_id='invalid-draft')
    run.execute()
    rows = [json.loads(line) for line in (run.run_dir / 'items.jsonl').read_text().splitlines()]
    assert rows and all(row['item_status'] == 'invalid' for row in rows)
    assert all(row['status'] == 'error' for row in rows)
    assert run.counts == {'done': 0, 'failed': 1, 'skipped': 0}
    manifest = json.loads((run.run_dir / 'manifest.json').read_text())
    assert manifest['status'] == 'partial'
    assert manifest['counts']['failed'] == 1

    # Resuming skips the recorded attempt, but must retain its failure status.
    resumed = make_run(config(repeats=1, conditions={'full': {}}), tmp_path,
                       provider=provider, run_id='invalid-draft')
    resumed.execute()
    manifest = json.loads((resumed.run_dir / 'manifest.json').read_text())
    assert manifest['status'] == 'partial'
