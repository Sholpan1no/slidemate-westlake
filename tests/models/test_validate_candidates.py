"""Synthetic fixtures only; these tests perform no network or model calls."""

from datetime import date
import json
import subprocess
import sys

import pytest

from scripts.validate_candidates import ROOT, load_yaml, main, validate_candidates


TODAY = date(2026, 11, 14)
EXAMPLE = ROOT / "models" / "candidates.example.yaml"


@pytest.fixture
def document():
    # Expand YAML aliases so individual mutations test one claim at a time.
    return json.loads(json.dumps(load_yaml(EXAMPLE)))


def fact(claim="EXAMPLE synthetic observation"):
    return {
        "claim": claim,
        "status": "partial",
        "source_url": "https://example.invalid/EXAMPLE",
        "retrieved_on": TODAY.isoformat(),
        "source_type": "unknown",
        "evaluation_setting": "EXAMPLE synthetic test setting",
        "notes": "EXAMPLE test only; no source opened or model tested.",
    }


def validate(document):
    return validate_candidates(document, today=TODAY)


def test_examples_are_unknown_and_clearly_marked(document):
    assert len(document["candidates"]) == 2
    assert all(c["record_type"] == "EXAMPLE" for c in document["candidates"])
    assert all(c["exact_model_id"]["claim"] == "unknown" for c in document["candidates"])
    assert validate(document) == ([], [])


@pytest.mark.parametrize("field", [
    "id", "record_type", "publisher", "family", "exact_model_id",
    "snapshot_or_alias_note", "release_date", "serving_route", "version_guarantee",
    "proposed_roles", "modalities", "context_limit", "pricing", "access_status",
    "license_and_material_terms", "evidence",
])
def test_required_candidate_fields(document, field):
    del document["candidates"][0][field]
    assert validate(document)[0]


@pytest.mark.parametrize("block", ["frontier", "popularity", "generation_fit", "judge_fit"])
@pytest.mark.parametrize("mutation", ["missing", "empty"])
def test_required_evidence_blocks(document, block, mutation):
    evidence = document["candidates"][0]["evidence"]
    if mutation == "missing":
        del evidence[block]
    else:
        evidence[block] = []
    assert validate(document)[0]


@pytest.mark.parametrize("field", [
    "claim", "status", "source_url", "retrieved_on", "source_type", "evaluation_setting", "notes",
])
def test_required_evidence_fields(document, field):
    del document["candidates"][0]["publisher"][field]
    assert validate(document)[0]


@pytest.mark.parametrize("status", ["supported", "partial", "unknown", "contradicted"])
def test_permitted_statuses(document, status):
    item = fact()
    item["status"] = status
    document["candidates"][0]["evidence"]["judge_fit"] = [item]
    assert validate(document) == ([], [])


@pytest.mark.parametrize("source_type", [
    "vendor_claim", "external_evaluation", "paper_reported", "campus_catalog_claim",
    "measured_locally", "unknown",
])
def test_permitted_source_types(document, source_type):
    item = fact()
    item["source_type"] = source_type
    document["candidates"][0]["publisher"] = item
    assert validate(document) == ([], [])


@pytest.mark.parametrize("field,value", [
    ("status", "verified"), ("source_type", "blog"),
    ("source_url", "unknown"), ("source_url", "/relative"),
    ("source_url", "https:///missing-host"), ("source_url", "https://example.invalid:bad"),
    ("source_url", "https://user:secret@example.invalid"),
    ("retrieved_on", "unknown"), ("retrieved_on", "2026-02-30"),
    ("retrieved_on", "2026-1-1"), ("retrieved_on", "2026-11-15"),
    ("claim", ""), ("claim", "   "), ("claim", None),
])
def test_known_claims_need_valid_provenance(document, field, value):
    item = fact()
    item[field] = value
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


def test_unknown_cannot_be_supported(document):
    document["candidates"][0]["publisher"]["status"] = "supported"
    assert validate(document)[0]


def test_pricing_requires_effective_date(document):
    pricing = document["candidates"][0]["pricing"]
    pricing["fact"] = fact()
    assert validate(document)[0]
    pricing["pricing_date"] = "2026-11-14"
    assert validate(document) == ([], [])


@pytest.mark.parametrize("field,claim", [
    ("release_date", "2026-02-30"), ("modalities", "text"),
    ("context_limit", 0), ("context_limit", True), ("context_limit", "1000"),
])
def test_field_types(document, field, claim):
    document["candidates"][0][field] = fact(claim)
    assert validate(document)[0]


def test_duplicate_identity_across_routes_and_roles_is_rejected(document):
    for candidate in document["candidates"]:
        candidate["exact_model_id"] = fact("EXAMPLE-fake-model")
    errors, _ = validate(document)
    assert any("duplicate exact_model_id" in error for error in errors)


def test_duplicate_candidate_id_is_rejected(document):
    document["candidates"][1]["id"] = document["candidates"][0]["id"]
    assert any("duplicate candidate id" in error for error in validate(document)[0])


@pytest.mark.parametrize("suffix", [
    "-high", "_low", " (medium)", " (reasoning effort high)",
    "-reasoning-effort-xhigh", "?reasoning_effort=high",
])
def test_effort_variants_are_flagged(document, suffix):
    document["candidates"][0]["exact_model_id"] = fact("EXAMPLE-fake-model")
    document["candidates"][1]["exact_model_id"] = fact("EXAMPLE-fake-model" + suffix)
    errors, warnings = validate(document)
    assert not errors
    assert any("counted as separate models" in warning for warning in warnings)


def test_settings_stay_inside_one_model(document):
    candidate = document["candidates"][0]
    candidate["exact_model_id"] = fact("EXAMPLE-fake-model")
    candidate["evidence"]["frontier"] = [fact(), fact()]
    candidate["evidence"]["frontier"][0]["evaluation_setting"] = "EXAMPLE effort low"
    candidate["evidence"]["frontier"][1]["evaluation_setting"] = "EXAMPLE effort high"
    assert validate(document) == ([], [])


@pytest.mark.parametrize("value", [None, [], {}, {"schema_version": 1, "candidates": [None]}])
def test_malformed_roots_fail_without_crashing(value):
    assert validate(value)[0]


def test_unknown_keys_and_bad_roles_are_rejected(document):
    document["candidates"][0]["selected"] = True
    document["candidates"][0]["proposed_roles"] = ["tutor"]
    assert len(validate(document)[0]) >= 2


def test_yaml_dates_remain_strings_and_duplicate_keys_fail(tmp_path):
    path = tmp_path / "test.yaml"
    path.write_text("retrieved_on: 2026-11-14\n")
    assert load_yaml(path)["retrieved_on"] == "2026-11-14"
    path.write_text("claim: unknown\nclaim: EXAMPLE\n")
    with pytest.raises(ValueError, match="duplicate YAML key"):
        load_yaml(path)


def test_cli_errors_and_strict_warnings(document, tmp_path, capsys):
    path = tmp_path / "candidates.yaml"
    document["candidates"][0]["exact_model_id"] = fact("EXAMPLE-fake-high")
    path.write_text(json.dumps(document))
    assert main([str(path)]) == 0
    assert "WARNING" in capsys.readouterr().err
    assert main([str(path), "--strict"]) == 1
    path.write_text("candidates: [")
    assert main([str(path)]) == 1
    assert main([str(tmp_path / "missing.yaml")]) == 1


def test_direct_script_works_outside_repo(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_candidates.py"), str(EXAMPLE), "--strict"],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
