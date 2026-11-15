"""Offline mutation tests: structural validity never certifies source support."""
from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.validate_candidates import ROOT, load_yaml
from scripts.validate_research import load_documents, validate_research

CUTOFF = date(2026, 11, 15)


@pytest.fixture
def documents():
    return deepcopy(load_documents(ROOT / 'models/research'))


def check(documents):
    return validate_research(documents, as_of=CUTOFF)


def test_corpus(documents):
    assert check(documents) == []


@pytest.mark.parametrize('path,value', [
    (('C', 'observations', 0, 'b_candidate_ref'), 'B-missing'),
    (('C', 'observations', 0, 'method_ref'), 'D01'),
    (('C', 'observations', 0, 'match_status'), 'verified'),
    (('C', 'observations', 0, 'scope'), 'exact-deployment'),
    (('C', 'observations', 0, 'id'), 'D01'),
    (('C', 'observations', 0, 'evidence', 'source_url'), 'https://user:pass@example.invalid'),
    (('C', 'observations', 0, 'evidence', 'source_kind'), 'unknown'),
    (('C', 'observations', 0, 'evidence', 'source_type'), 'blog'),
    (('C', 'observations', 0, 'evidence', 'retrieved_on'), '2026-02-30'),
    (('C', 'observations', 0, 'evidence', 'retrieved_on'), '2026-11-16'),
    (('C', 'observations', 0, 'result', 'execution_date'), '2026-11-16'),
    (('C', 'observations', 0, 'result', 'leaderboard_date'), '2026-2-1'),
    (('D', 'papers', 0, 'source_url'), '/relative'),
    (('D', 'papers', 0, 'status'), 'verified'),
    (('D', 'papers', 0, 'retrieved_on'), 'unknown'),
    (('D', 'author_config_observations', 0, 'paper_ref'), 'C-ARENA-01'),
    (('D', 'author_config_observations', 0, 'pinned_verification', 'commit'), 'main'),
    (('D', 'author_config_observations', 0, 'pinned_verification', 'sha256'), 'bad'),
    (('D', 'author_config_observations', 0, 'pinned_verification', 'source_url'), 'https://example.invalid/main/config.py'),
    (('D', 'author_config_observations', 0, 'pinned_verification', 'retrieved_on'), '2026-11-16'),
    (('D', 'author_config_observations', 0, 'pinned_verification', 'paper_run_linkage'), 'confirmed'),
    (('map', 'links', 0, 'source_ids'), ['D01', 'missing']),
    (('map', 'links', 0, 'relationship'), 'equivalent'),
    (('map', 'links', 0, 'identity_scope'), ''),
    (('map', 'links', 0, 'source_ids'), ['D01', 'D01']),
    (('map', 'links', 0, 'id'), []),
    (('C', 'methods'), {}),
    (('D', 'papers'), []),
    (('C', 'observations', 0), None),
])
def test_reject_invalid_records(documents, path, value):
    target = documents
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert check(documents)


@pytest.mark.parametrize('stream,group,key', [
    ('C', 'observations', 'evidence'), ('C', 'observations', 'method_ref'),
    ('D', 'papers', 'source_location'), ('D', 'author_config_observations', 'pinned_verification'),
    ('map', 'links', 'supporting_evidence'),
])
def test_missing_fields(documents, stream, group, key):
    del documents[stream][group][0][key]
    assert check(documents)


def test_missing_map_coverage(documents):
    documents['map']['unmatched'] = documents['map']['unmatched'][1:]
    assert check(documents)


def test_unknown_dates_do_not_become_known_or_require_clock(documents):
    assert documents['C']['observations'][0]['result']['execution_date'] == 'unknown'
    assert validate_research(documents) == []


def test_source_claim_not_verified(documents):
    documents['C']['observations'][0]['evidence']['claim'] = 'Synthetic unsupported factual claim'
    assert check(documents) == []


def test_duplicate_yaml_keys(tmp_path):
    path = tmp_path / 'bad.yaml'
    path.write_text('papers: []\npapers: []\n')
    with pytest.raises(ValueError, match='duplicate YAML key'):
        load_yaml(path)


def test_cli_deterministic_and_does_not_mutate_inputs():
    root = ROOT / 'models/research'
    before = {p: p.read_bytes() for p in root.rglob('*.yaml')}
    results = []
    for zone, seed in [('UTC', '1'), ('Asia/Shanghai', '77')]:
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/validate_research.py'),
                                 '--as-of', CUTOFF.isoformat()], cwd=ROOT, text=True,
                                capture_output=True, env={**os.environ, 'TZ': zone, 'PYTHONHASHSEED': seed})
        assert result.returncode == 0, result.stderr + result.stdout
        results.append(result.stdout)
    assert results[0] == results[1]
    assert json.loads(results[0])['diagnostics'] == []
    assert all(p.read_bytes() == content for p, content in before.items())


def test_cli_bad_input(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/validate_research.py'),
                             '--root', str(tmp_path)], text=True, capture_output=True)
    assert result.returncode == 1
    assert json.loads(result.stdout)['diagnostics']
