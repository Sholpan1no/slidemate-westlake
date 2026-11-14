"""Synthetic fixtures only; these tests perform no network or model calls."""

from datetime import date
import json
import subprocess
import sys

import pytest

from scripts.validate_candidates import ROOT, load_yaml, main, validate_candidates


CUTOFF = date(2026, 11, 14)
EXAMPLE = ROOT / "models" / "candidates.example.yaml"


@pytest.fixture
def document():
    # Expand YAML aliases so individual mutations test one claim at a time.
    return json.loads(json.dumps(load_yaml(EXAMPLE)))


def fact(claim="EXAMPLE synthetic observation"):
    return {
        "claim": claim,
        "status": "partial",
        "source_kind": "public_http",
        "source_url": "https://example.invalid/EXAMPLE",
        "private_artifact": "unknown",
        "retrieved_on": CUTOFF.isoformat(),
        "source_type": "unknown",
        "evaluation_setting": "EXAMPLE synthetic test setting",
        "notes": "EXAMPLE test only; no source opened or model tested.",
    }


def validate(document):
    return validate_candidates(document, as_of=CUTOFF, allow_examples=True)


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
    "claim", "status", "source_kind", "source_url", "private_artifact", "retrieved_on", "source_type", "evaluation_setting", "notes",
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
    assert any(error["code"] == "identity.duplicate_model_id" for error in errors)


def test_duplicate_candidate_id_is_rejected(document):
    document["candidates"][1]["id"] = document["candidates"][0]["id"]
    assert any(error["code"] == "identity.duplicate_candidate_id" for error in validate(document)[0])


@pytest.mark.parametrize("suffix", [
    "-high", "_low", " (medium)", " (reasoning effort high)",
    "-reasoning-effort-xhigh", "?reasoning_effort=high",
])
def test_effort_variants_are_flagged(document, suffix):
    document["candidates"][0]["exact_model_id"] = fact("EXAMPLE-fake-model")
    document["candidates"][1]["exact_model_id"] = fact("EXAMPLE-fake-model" + suffix)
    errors, warnings = validate(document)
    assert not errors
    assert any(warning["code"] == "identity.possible_effort_duplicates" for warning in warnings)


def test_settings_stay_inside_one_model(document):
    candidate = document["candidates"][0]
    candidate["exact_model_id"] = fact("EXAMPLE-fake-model")
    candidate["evidence"]["frontier"] = [fact(), fact()]
    candidate["evidence"]["frontier"][0]["evaluation_setting"] = "EXAMPLE effort low"
    candidate["evidence"]["frontier"][1]["evaluation_setting"] = "EXAMPLE effort high"
    assert validate(document) == ([], [])


@pytest.mark.parametrize("value", [None, [], {}, {"schema_version": 2, "candidates": [None]}])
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
    assert main([str(path), "--allow-examples"]) == 0
    assert "WARNING" in capsys.readouterr().err
    assert main([str(path), "--allow-examples", "--strict"]) == 1
    path.write_text("candidates: [")
    assert main([str(path)]) == 1
    assert main([str(tmp_path / "missing.yaml")]) == 2


def test_direct_script_works_outside_repo(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_candidates.py"), str(EXAMPLE),
         "--allow-examples", "--strict"],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_examples_rejected_by_default_and_accepted_explicitly(document, capsys):
    errors, warnings = validate_candidates(document)
    assert not warnings
    assert [(e["code"], e["record_id"], e["path"]) for e in errors] == [
        ("example.not_allowed", "EXAMPLE_A", "/candidates/0/record_type"),
        ("example.not_allowed", "EXAMPLE_B", "/candidates/1/record_type"),
    ]
    assert main([str(EXAMPLE)]) == 1
    assert "--allow-examples" in capsys.readouterr().err
    assert main([str(EXAMPLE), "--allow-examples"]) == 0
    assert "Valid candidate collection" in capsys.readouterr().out


def test_non_example_records_do_not_need_opt_in(document):
    for candidate in document["candidates"]:
        candidate["record_type"] = "candidate"
    assert validate_candidates(document) == ([], [])


def test_example_opt_in_does_not_skip_structural_validation(document):
    del document["candidates"][0]["publisher"]
    errors, _ = validate_candidates(document, allow_examples=True)
    assert any(e["code"] == "schema.required" and e["record_id"] == "EXAMPLE_A" for e in errors)
    assert not any(e["code"] == "example.not_allowed" for e in errors)


def test_default_dates_never_consult_clock(document, monkeypatch):
    class NoClock(date):
        @classmethod
        def today(cls):
            raise AssertionError("validation must not consult today's date")

    monkeypatch.setattr("scripts.validate_candidates.date", NoClock)
    document["candidates"][0]["publisher"] = fact()
    document["candidates"][0]["publisher"]["retrieved_on"] = "9999-12-31"
    assert validate_candidates(document, allow_examples=True) == ([], [])


@pytest.mark.parametrize("retrieved,has_error", [
    ("2026-11-13", False), ("2026-11-14", False), ("2026-11-15", True), ("unknown", False),
])
def test_explicit_retrieval_cutoff_is_inclusive(document, retrieved, has_error):
    item = document["candidates"][0]["publisher"]
    item["retrieved_on"] = retrieved
    errors, warnings = validate(document)
    assert not warnings
    assert bool(errors) == has_error
    if has_error:
        assert errors == [{
            "code": "date.after_as_of", "severity": "error", "record_id": "EXAMPLE_A",
            "path": "/candidates/0/publisher/retrieved_on",
            "message": "retrieval date is after explicit cutoff 2026-11-14",
        }]


def test_cutoff_does_not_restrict_release_or_pricing_dates(document):
    candidate = document["candidates"][0]
    candidate["release_date"] = fact("2027-01-01")
    candidate["pricing"] = {"fact": fact(), "pricing_date": "2027-01-01"}
    assert validate(document) == ([], [])


def test_cli_cutoff_and_default_syntax_only(document, tmp_path, capsys):
    path = tmp_path / "candidates.yaml"
    document["candidates"][0]["publisher"]["retrieved_on"] = "9999-12-31"
    path.write_text(json.dumps(document))
    args = [str(path), "--allow-examples", "--format", "json"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == {"diagnostics": [], "exit_code": 0}
    assert main([*args, "--as-of", "2026-11-14"]) == 1
    assert json.loads(capsys.readouterr().out)["diagnostics"][0]["code"] == "date.after_as_of"
    document["candidates"][0]["publisher"]["retrieved_on"] = "2026-02-30"
    path.write_text(json.dumps(document))
    assert main(args) == 1
    assert json.loads(capsys.readouterr().out)["diagnostics"][0]["code"] == "schema.anyOf"


@pytest.mark.parametrize("cutoff", ["2026-02-30", "2026-1-01", "20261114", "unknown"])
def test_invalid_cutoffs_are_json_usage_errors(cutoff, capsys):
    assert main([str(EXAMPLE), "--format=json", "--as-of", cutoff]) == 2
    captured = capsys.readouterr()
    assert not captured.err
    output = json.loads(captured.out)
    assert output["exit_code"] == 2
    assert output["diagnostics"][0]["code"] == "cli.arguments"
    assert output["diagnostics"][0]["record_id"] is None
    assert output["diagnostics"][0]["path"] == ""


@pytest.mark.parametrize("contents,code,exit_code", [
    ("candidates: [", "input.yaml", 1),
    ("schema_version: 1\nschema_version: 1\n", "input.yaml", 1),
    (None, "input.read", 2),
])
def test_input_errors_have_json_diagnostics(tmp_path, capsys, contents, code, exit_code):
    path = tmp_path / "input.yaml"
    if contents is not None:
        path.write_text(contents)
    assert main([str(path), "--format", "json"]) == exit_code
    captured = capsys.readouterr()
    assert not captured.err
    output = json.loads(captured.out)
    assert output["exit_code"] == exit_code
    assert output["diagnostics"][0]["code"] == code


def test_json_warnings_keep_severity_when_strict(document, tmp_path, capsys):
    path = tmp_path / "input.yaml"
    document["candidates"][0]["exact_model_id"] = fact("EXAMPLE-fake-high")
    path.write_text(json.dumps(document))
    args = [str(path), "--allow-examples", "--format", "json"]
    assert main(args) == 0
    normal = json.loads(capsys.readouterr().out)
    assert main([*args, "--strict"]) == 1
    strict = json.loads(capsys.readouterr().out)
    assert normal["diagnostics"] == strict["diagnostics"]
    assert {d["severity"] for d in strict["diagnostics"]} == {"warning"}


def test_json_is_deterministic_and_inputs_are_unchanged(document, tmp_path):
    import os

    document["candidates"][0]["publisher"] = fact()
    document["candidates"][0]["publisher"]["source_url"] = "https:///missing-host"
    document["candidates"][0]["publisher"]["retrieved_on"] = "2026-11-15"
    for candidate in document["candidates"]:
        candidate["exact_model_id"] = fact("EXAMPLE-fake-high")
    path = tmp_path / "input.yaml"
    path.write_text(json.dumps(document))
    schema = ROOT / "models" / "candidates.schema.yaml"
    before = {p: p.read_bytes() for p in (path, EXAMPLE, schema)}
    command = [sys.executable, str(ROOT / "scripts" / "validate_candidates.py"), str(path),
               "--allow-examples", "--as-of", "2026-11-14", "--format", "json"]
    outputs = []
    for seed, timezone in [("1", "UTC"), ("42", "Pacific/Honolulu")]:
        result = subprocess.run(command, capture_output=True, text=True,
                                env={**os.environ, "PYTHONHASHSEED": seed, "TZ": timezone})
        assert result.returncode == 1
        assert not result.stderr
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1]
    output = json.loads(outputs[0])
    diagnostics = output["diagnostics"]
    assert len(diagnostics) >= 5
    assert all(set(d) == {"code", "severity", "record_id", "path", "message"} for d in diagnostics)
    assert diagnostics == sorted(diagnostics, key=lambda d: (
        d["severity"] != "error", d["path"], d["code"], d["record_id"] or "", d["message"],
    ))
    assert {p: p.read_bytes() for p in before} == before


def test_validation_does_not_mutate_document(document):
    before = json.dumps(document, sort_keys=True)
    validate_candidates(document, allow_examples=True, as_of=CUTOFF)
    assert json.dumps(document, sort_keys=True) == before


def private_fact():
    item = fact()
    item.update(source_kind="private_artifact", source_url="unknown", source_type="campus_catalog_claim")
    item["private_artifact"] = {
        "evidence_ref": "EXAMPLE-private-catalog",
        "sha256": "ab" * 32,
        "inspected_on": CUTOFF.isoformat(),
        "description": "Synthetic test only: research owner holds catalog item EXAMPLE-private-catalog.",
    }
    return item


def test_known_private_claim_has_complete_traceable_provenance(document):
    document["candidates"][0]["modalities"] = private_fact()
    document["candidates"][0]["modalities"]["claim"] = ["text", "image"]
    assert validate(document) == ([], [])


@pytest.mark.parametrize("field", ["evidence_ref", "sha256", "inspected_on", "description"])
def test_private_artifact_requires_each_locator_field(document, field):
    item = private_fact()
    del item["private_artifact"][field]
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


@pytest.mark.parametrize("digest", ["unknown", "", "ab" * 31, "ab" * 33, "AB" * 32, "g" * 64, 42])
def test_malformed_private_digests_are_rejected(document, digest):
    item = private_fact()
    item["private_artifact"]["sha256"] = digest
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


@pytest.mark.parametrize("ref", ["unknown", "", "/tmp/fixture", "file:///tmp/fixture", "../fixture", "a b"])
def test_incomplete_or_path_like_private_refs_are_rejected(document, ref):
    item = private_fact()
    item["private_artifact"]["evidence_ref"] = ref
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


@pytest.mark.parametrize("field,value", [
    ("source_kind", "unknown"), ("source_url", "https://example.invalid/EXAMPLE"),
    ("source_type", "unknown"), ("retrieved_on", "unknown"), ("private_artifact", "unknown"),
])
def test_private_source_cannot_use_incomplete_or_mixed_provenance(document, field, value):
    item = private_fact()
    item[field] = value
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


def test_unknown_url_is_not_a_shortcut_for_known_public_claim(document):
    item = fact()
    item["source_url"] = "unknown"
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]
    item["source_kind"] = "unknown"
    assert validate(document)[0]


def test_public_and_private_locators_cannot_be_combined(document):
    item = fact()
    item["private_artifact"] = private_fact()["private_artifact"]
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


@pytest.mark.parametrize("description", ["unknown", " ", "Find it at /tmp/synthetic-artifact.",
                                          "Find it at file:///tmp/synthetic-artifact.",
                                          "Find it at C:\\synthetic\\artifact."])
def test_private_descriptions_require_content_and_no_filesystem_path(document, description):
    item = private_fact()
    item["private_artifact"]["description"] = description
    document["candidates"][0]["publisher"] = item
    assert validate(document)[0]


@pytest.mark.parametrize("inspected,cutoff,code", [
    ("2026-11-14", "2026-11-14", None),
    ("2026-11-15", "2026-11-15", None),
    ("2026-11-15", "2026-11-14", "date.after_as_of"),
    ("2026-11-13", "2026-11-15", "source.inspection_before_retrieval"),
    ("2026-02-30", "2026-11-15", "schema.anyOf"),
    ("unknown", "2026-11-15", "schema.anyOf"),
])
def test_private_inspection_dates_and_explicit_cutoff(document, inspected, cutoff, code):
    item = private_fact()
    item["private_artifact"]["inspected_on"] = inspected
    document["candidates"][0]["publisher"] = item
    errors, warnings = validate_candidates(document, allow_examples=True, as_of=date.fromisoformat(cutoff))
    assert not warnings
    if code is None:
        assert not errors
    else:
        assert any(e["code"] == code for e in errors)


def test_private_reference_identifies_one_digest_across_records(document):
    document["candidates"][0]["publisher"] = private_fact()
    document["candidates"][1]["publisher"] = private_fact()
    assert validate(document) == ([], [])
    document["candidates"][1]["publisher"]["private_artifact"]["sha256"] = "cd" * 32
    errors, _ = validate(document)
    assert any(e["code"] == "source.private_ref_conflict" and e["record_id"] == "EXAMPLE_B" for e in errors)


def test_validator_does_not_open_private_files_or_certify_digest(document, monkeypatch):
    from pathlib import Path

    def forbidden_read(*args, **kwargs):
        raise AssertionError("private artifact reads are not part of metadata validation")

    document["candidates"][0]["publisher"] = private_fact()
    monkeypatch.setattr(Path, "read_bytes", forbidden_read)
    # Synthetic digest has no corresponding file. Acceptance checks format only.
    assert validate(document) == ([], [])


def test_v1_is_rejected_with_explicit_migration_diagnostic(document, tmp_path, capsys):
    document["schema_version"] = 1
    path = tmp_path / "v1.yaml"
    path.write_text(json.dumps(document))
    before = path.read_bytes()
    assert main([str(path), "--allow-examples", "--format", "json"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["diagnostics"][0]["code"] == "version.unsupported"
    assert "migrate" in output["diagnostics"][0]["message"]
    assert path.read_bytes() == before


def test_committed_pilot_has_two_non_example_records_and_valid_metadata():
    pilot = load_yaml(ROOT / "models" / "candidates.pilot.yaml")
    assert len(pilot["candidates"]) == 2
    assert all(item["record_type"] == "candidate" for item in pilot["candidates"])
    assert validate_candidates(pilot, as_of=date(2026, 11, 15)) == ([], [])
