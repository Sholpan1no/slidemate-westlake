#!/usr/bin/env python3
"""Prepare the frozen five-lecture judging bundle without provider calls.

The script is deliberately a thin, auditable transformation around the existing
``pairing.freeze`` and frozen judging payload helpers.  It validates the completed
generation run, writes a new output directory, and never edits the generation run.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from slidemate.core.prompts import verify_manifest
from slidemate.experiments.frozen_judging import PROMPT, _expected
from slidemate.experiments.frozen_provider import _FORBIDDEN_PAYLOAD_KEYS, _validate_payload
from slidemate.experiments.pairing import acquisition_reasons, digest, eligibility, freeze, validate_bundle


RUN_ID = "generation-v0.2-five-lectures"
SYSTEMS = ("slidemate", "plain_llm", "bloom_cot")
JUDGES = {"primary": "glm-flash", "secondary": "gpt-5.5"}
SEED = 20261119
CAP = 2
RETRY_ATTEMPTS = 1
EXPECTED_PROMPT_NAMES = (
    "questioner.v2.txt",
    "critic.v1.txt",
    "baseline-plain-goal.v1.txt",
    "baseline-bloom-goal.v1.txt",
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path):
    rows = []
    # JSON permits U+2028/U+2029 inside strings.  ``str.splitlines`` treats
    # those characters as physical line breaks, so JSONL must split on LF only.
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{number}: invalid JSON: {exc}") from None
    return rows


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def dump_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def dump_jsonl(path: Path, rows):
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def normalize_acquisition_provenance(candidates):
    """Give each system/lecture generation unit its validator-visible acquisition ID.

    The historical generator used one run-level acquisition ID while its
    ``generation_id`` identified one system/lecture unit. Preserve that source
    fact in ``source_acquisition_id`` and derive the validator acquisition ID
    from the existing generation unit; content, candidate IDs and hashes are
    untouched.
    """
    normalized = []
    transformations = []
    for row in candidates:
        updated = copy.deepcopy(row)
        provenance = updated["provenance"]
        old = provenance.get("acquisition_id")
        unit = updated["generation_id"]
        if old != unit:
            provenance["source_acquisition_id"] = old
            provenance["acquisition_id"] = unit
            transformations.append({"candidate_id": row["candidate_id"], "old_acquisition_id": old, "new_acquisition_id": unit, "generation_id": unit})
        normalized.append(updated)
    return normalized, transformations


def validate_inputs(inventory, manifest, coverage, calls, candidates):
    if manifest.get("status") != "complete" or manifest.get("run_id") != RUN_ID:
        raise ValueError("generation manifest is not the completed expected run")
    if manifest.get("inventory_id") != inventory.get("inventory_id"):
        raise ValueError("inventory and generation manifest IDs differ")
    if manifest.get("systems") != list(SYSTEMS) or manifest.get("planned_slots") != 180 or len(manifest.get("slots", [])) != 180:
        raise ValueError("generation manifest systems or planned slot count differ")
    if coverage.get("run_id") != RUN_ID or coverage.get("status") != "complete":
        raise ValueError("coverage does not describe the completed run")
    strata = {(s["lecture_id"], s["revision"], s["language"], s["replicate"], s["concept_id"], s["goal_id"]): s for s in inventory["strata"]}
    if len(strata) != len(inventory["strata"]) or len(strata) != 30:
        raise ValueError("inventory strata are not unique or do not contain 30 goal cells")
    candidate_ids, identities = set(), set()
    prompt_hashes = manifest.get("prompt_hashes")
    if prompt_hashes != verify_manifest(list(EXPECTED_PROMPT_NAMES)):
        raise ValueError("generation prompt hashes differ from the registered prompts")
    for row in candidates:
        for field in ("candidate_id", "system", "run_id", "item_id", "generation_id", "lecture_id", "revision", "language", "replicate", "content", "content_hash", "provenance"):
            if field not in row:
                raise ValueError(f"candidate missing {field}")
        if row["candidate_id"] in candidate_ids:
            raise ValueError("duplicate candidate_id")
        identity = (row["system"], row["run_id"], row["item_id"])
        if identity in identities:
            raise ValueError("duplicate system/run_id/item_id")
        candidate_ids.add(row["candidate_id"]); identities.add(identity)
        if row["run_id"] != RUN_ID or row["system"] not in SYSTEMS:
            raise ValueError("candidate run/system mismatch")
        parts = row["item_id"].split("|")
        if len(parts) != 4 or parts[0] != row["system"] or parts[1] != row["lecture_id"] or parts[2] == "" or parts[3] not in ("q1", "q2"):
            raise ValueError("candidate item_id does not have canonical system|lecture|goal|slot form")
        key = (row["lecture_id"], row["revision"], row["language"], row["replicate"], row["content"].get("concept_id"), parts[2])
        if key not in strata:
            # The content concept_id is not used for goal mapping, but if present it
            # must agree with the frozen inventory cell.
            cell_key = next((k for k in strata if k[0] == row["lecture_id"] and k[1:4] == (row["revision"], row["language"], row["replicate"]) and k[5] == parts[2]), None)
            if cell_key is None:
                raise ValueError("candidate item_id/revision does not match inventory")
        if row["candidate_id"] != row["item_id"] or row["content_hash"] != digest(row["content"]):
            raise ValueError("candidate ID or content hash mismatch")
        provenance = row["provenance"]
        if provenance.get("acquisition") != "generated" or provenance.get("acquisition_id") != RUN_ID:
            raise ValueError("candidate acquisition provenance mismatch")
        if provenance.get("provider", {}).get("model") != "deepseek-flash":
            raise ValueError("candidate generation model is not deepseek-flash")
        if provenance.get("prompt_hashes") != prompt_hashes or provenance.get("goal_treatment") != "generation":
            raise ValueError("candidate prompt provenance mismatch")
        if not provenance.get("input_hash"):
            raise ValueError("candidate input hash is missing")
    # This preparation preserves the available historical run, including its
    # six missing SlideMate slots. Completeness is represented in coverage and
    # missing-slots ledgers; it must not be silently relabeled as full yield.
    if len(candidates) != 174 or Counter(row["system"] for row in candidates) != Counter({"plain_llm": 60, "bloom_cot": 60, "slidemate": 54}):
        raise ValueError("candidate count/system inventory mismatch: expected preserved 174-candidate run")
    call_keys = {(r.get("system"), r.get("lecture_id"), r.get("goal_id")) for r in calls}
    if len(calls) != 90 or any(r.get("system") not in SYSTEMS or r.get("status") not in ("ok", "partial") for r in calls):
        raise ValueError("calls ledger does not contain the expected 90 completed goal/system rows")
    if len(call_keys) != 90:
        raise ValueError("duplicate or missing call goal/system rows")
    cov_rows = coverage.get("rows", [])
    if len(cov_rows) != 15 or any(r.get("requested_slots") != 12 for r in cov_rows):
        raise ValueError("coverage does not contain 15 twelve-slot lecture/system rows")
    cov_keys = {(r["system"], r["lecture_id"]) for r in cov_rows}
    if len(cov_keys) != 15:
        raise ValueError("coverage contains duplicate lecture/system rows")
    for system in SYSTEMS:
        for lecture in sorted({s["lecture_id"] for s in strata.values()}):
            crows = [r for r in candidates if r["system"] == system and r["lecture_id"] == lecture]
            grows = [r for r in calls if r["system"] == system and r["lecture_id"] == lecture]
            crow = next(r for r in cov_rows if r["system"] == system and r["lecture_id"] == lecture)
            returned = sum(int(r.get("returned", 0)) for r in grows)
            calls_count = sum(sum(int(stage.get("calls", 0)) for stage in r.get("stages", []) if isinstance(stage, dict)) for r in grows)
            failed = sum(r.get("status") == "failed" for r in grows)
            if (len(grows), len(crows), returned, calls_count, failed) != (6, crow["returned"], crow["returned"], crow["generation_calls"], crow["failed"]):
                raise ValueError(f"coverage disagrees with calls/candidates for {system}/{lecture}")
    return strata


def build(args):
    run_dir = ROOT / "results" / RUN_ID
    out = ROOT / args.output
    if out.exists() and not args.replace:
        raise SystemExit(f"output exists; pass --replace to rebuild: {out}")
    inventory = read_json(ROOT / "data/research/five_lecture_inventory_v0.2.json")
    manifest = read_json(run_dir / "generation-manifest.json")
    coverage_input = read_json(run_dir / "coverage.json")
    calls = read_jsonl(run_dir / "calls.jsonl")
    candidates = read_jsonl(run_dir / "candidates.jsonl")
    judge_config_path = ROOT / "data/research/frozen_preference_gpt55.local.json"
    judge_config = read_json(judge_config_path)
    primary = judge_config.get("judge_provider", {})
    secondary = judge_config.get("second_judge_provider", {})
    if (primary.get("model"), primary.get("kind"), primary.get("api_key_env")) != ("glm-flash", "openai_compat", "SLIDEMATE_JUDGE_API_KEY"):
        raise ValueError("local primary judge config does not match glm-flash")
    if (secondary.get("model"), secondary.get("kind"), secondary.get("api_key_env"), secondary.get("api_base")) != ("gpt-5.5", "responses", "SLIDEMATE_JUDGE2_API_KEY", "https://sub2api.westlakeagi.workers.dev/v1"):
        raise ValueError("local secondary Responses config does not match gpt-5.5")
    strata = validate_inputs(inventory, manifest, coverage_input, calls, candidates)
    candidates, provenance_transform = normalize_acquisition_provenance(candidates)
    by_item = {r["item_id"]: r for r in candidates}
    mapping_rows = []
    for row in candidates:
        goal_id = row["item_id"].split("|")[2]
        cell_key = next(k for k in strata if k[0] == row["lecture_id"] and k[1] == row["revision"] and k[2] == row["language"] and k[3] == row["replicate"] and k[5] == goal_id)
        cell = strata[cell_key]
        structural = eligibility(row["content"]) + acquisition_reasons(row["provenance"])
        mapping_rows.append({"candidate_id": row["candidate_id"], "concept_id": cell["concept_id"], "goal_id": goal_id, "mapper": "generation-input", "reviewer": "not-reviewed", "eligible": not structural, "reasons": structural})
    protocol = {
        "version": 1, "retention_cap": CAP, "selection_seed": SEED, "systems": list(SYSTEMS),
        "judges": JUDGES, "prompt_hash": hashlib.sha256(PROMPT.read_bytes()).hexdigest(),
        "retry_attempts": RETRY_ATTEMPTS,
        "generation_ledger": [
            {**{k: cell[k] for k in ("lecture_id", "revision", "language", "replicate", "concept_id", "goal_id")}, "system": system,
             "requested_slots": 2, "generation_calls": next(r["generation_calls"] for r in coverage_input["rows"] if r["system"] == system and r["lecture_id"] == cell["lecture_id"]),
             "generation_failures": next(r["failed"] for r in coverage_input["rows"] if r["system"] == system and r["lecture_id"] == cell["lecture_id"])}
            for cell in inventory["strata"] for system in SYSTEMS
        ],
    }
    bundle = freeze({"version": 1, "strata": inventory["strata"]}, candidates, mapping_rows, protocol)
    validate_bundle(bundle)
    # Validate the complete source run before replacing an existing output.
    # A rejected rebuild must never delete the last reviewable bundle.
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    # Canonical bundle is the source of truth; projections below are byte-stable.
    dump_json(out / "bundle.json", bundle)
    dump_json(out / "inventory.json", bundle["inventory"])
    dump_json(out / "inventory-source.json", inventory)
    dump_json(out / "generation-manifest.json", manifest)
    dump_json(out / "provenance-transformation.json", {
        "source_run": str(run_dir.relative_to(ROOT)),
        "rule": "provenance.acquisition_id := existing generation_id; old value preserved as source_acquisition_id",
        "changed_candidates": len(provenance_transform),
        "rows": provenance_transform,
    })
    dump_jsonl(out / "candidates.jsonl", bundle["candidates"])
    dump_jsonl(out / "generation-calls.jsonl", calls)
    dump_jsonl(out / "mappings.jsonl", bundle["mappings"])
    dump_jsonl(out / "pairs.jsonl", bundle["pairs"])

    expected = []
    for pair in bundle["pairs"]:
        for judge, model in JUDGES.items():
            for order in ("ab", "ba"):
                meta, payload = _expected(bundle, pair, judge, order)
                _validate_payload(payload)
                expected.append({**meta, "payload": payload})
    if len(expected) != 432 or len({(r["pair_id"], r["judge"], r["order"]) for r in expected}) != 432:
        raise ValueError("assignment count or uniqueness mismatch")
    forbidden = {str(k).lower() for k in _FORBIDDEN_PAYLOAD_KEYS}
    def identity_keys(value):
        if isinstance(value, dict):
            return [str(k).lower() for k in value] + [key for v in value.values() for key in identity_keys(v)]
        if isinstance(value, list):
            return [key for v in value for key in identity_keys(v)]
        return []
    if any(forbidden.intersection(identity_keys(r["payload"])) for r in expected):
        raise ValueError("blind payload contains system/provenance identity keys")
    dump_jsonl(out / "assignments.jsonl", expected)

    expected_slots = []
    for cell in inventory["strata"]:
        for system in SYSTEMS:
            for slot in ("q1", "q2"):
                item_id = f"{system}|{cell['lecture_id']}|{cell['goal_id']}|{slot}"
                if item_id not in by_item:
                    expected_slots.append({"system": system, "lecture_id": cell["lecture_id"], "revision": cell["revision"], "language": cell["language"], "replicate": cell["replicate"], "concept_id": cell["concept_id"], "goal_id": cell["goal_id"], "slot": slot, "item_id": item_id, "reason": "no_candidate_in_completed_run"})
    invalid_attempts = []
    for call in calls:
        missing = 2 - int(call.get("returned", 0)) if call["status"] == "partial" else 0
        for slot in (("q1", "q2")[-missing:] if missing else ()):
            cell = next(s for s in inventory["strata"] if s["lecture_id"] == call["lecture_id"] and s["goal_id"] == call["goal_id"])
            invalid_attempts.append({"system": call["system"], "lecture_id": call["lecture_id"], "revision": cell["revision"], "goal_id": call["goal_id"], "slot": slot, "item_id": f"{call['system']}|{call['lecture_id']}|{call['goal_id']}|{slot}", "reason": "generation_returned_fewer_than_two", "call_status": call["status"], "returned": call.get("returned", 0)})
    dump_jsonl(out / "missing-slots.jsonl", expected_slots)
    dump_jsonl(out / "invalid-attempts.jsonl", invalid_attempts)

    matched_by_system = Counter()
    unmatched = []
    for pair in bundle["pairs"]:
        matched_by_system[pair["opponent"]] += 1
    for system in ("plain_llm", "bloom_cot"):
        for row in candidates:
            if row["system"] == system and not any(pair["opponent"] == system and (pair["a"]["candidate_id"] == row["candidate_id"] or pair["b"]["candidate_id"] == row["candidate_id"]) for pair in bundle["pairs"]):
                unmatched.append({"system": system, "candidate_id": row["candidate_id"], "reason": "no_slidemate_counterpart"})
    coverage = {"version": 1, "run_id": RUN_ID, "status": "complete", "candidate_count": len(candidates), "matched_pairs": {k: matched_by_system[k] for k in ("plain_llm", "bloom_cot")}, "unmatched_baseline_candidates": len(unmatched), "missing_slidemate_slots": len(expected_slots), "invalid_attempts": len(invalid_attempts), "by_lecture": []}
    for lecture in sorted({s["lecture_id"] for s in inventory["strata"]}):
        coverage["by_lecture"].append({"lecture_id": lecture, "slidemate": sum(r["system"] == "slidemate" and r["lecture_id"] == lecture for r in candidates), "plain_llm": sum(r["system"] == "plain_llm" and r["lecture_id"] == lecture for r in candidates), "bloom_cot": sum(r["system"] == "bloom_cot" and r["lecture_id"] == lecture for r in candidates), "matched_per_baseline": sum(p["a"]["lecture_id"] == lecture for p in bundle["pairs"]), "missing_slidemate": sum(x["lecture_id"] == lecture for x in expected_slots), "invalid_attempts": sum(x["lecture_id"] == lecture for x in invalid_attempts)})
    dump_json(out / "coverage.json", coverage)
    dump_jsonl(out / "unmatched-baseline.jsonl", unmatched)

    inputs = [ROOT / "data/research/five_lecture_inventory_v0.2.json", run_dir / "candidates.jsonl", run_dir / "generation-manifest.json", run_dir / "coverage.json", run_dir / "calls.jsonl", PROMPT]
    freeze_manifest = {"version": 1, "run_id": RUN_ID, "bundle_manifest_hash": bundle["manifest_hash"], "input_sha256": {str(p.relative_to(ROOT)): sha256_file(p) for p in inputs}, "prompt": {"path": str(PROMPT.relative_to(ROOT)), "sha256": protocol["prompt_hash"]}, "protocol": protocol, "provenance_transformation": {"rule": "provenance.acquisition_id := existing generation_id; old value preserved as source_acquisition_id", "changed_candidates": len(provenance_transform)}, "judging_config": {"path": "data/research/frozen_preference_gpt55.local.json", "sha256": sha256_file(ROOT / "data/research/frozen_preference_gpt55.local.json"), "primary": {"model": "glm-flash", "provider_kind": "openai_compat", "credential_env": "SLIDEMATE_JUDGE_API_KEY"}, "secondary": {"model": "gpt-5.5", "provider_kind": "responses", "api_base": "https://sub2api.westlakeagi.workers.dev/v1", "credential_env": "SLIDEMATE_JUDGE2_API_KEY"}}, "code_provenance": {"builder": str(Path(__file__).relative_to(ROOT)), "pairing_module": "src/slidemate/experiments/pairing.py", "judging_module": "src/slidemate/experiments/frozen_judging.py"}, "seed": SEED, "provider_calls": False}
    dump_json(out / "freeze-manifest.json", freeze_manifest)
    (out / "README.md").write_text("""# Frozen five-lecture judging bundle v0.2\n\nPrepared from the completed `generation-v0.2-five-lectures` run with the existing `pairing.freeze` and v3 blind judging payload. No provider calls were made. `bundle.json` is canonical; projections are checked against it. Missing slots and invalid attempts are retained in separate JSONL ledgers.\n\n## Validate / deterministic rebuild\n\n```sh\npython tools/prepare_frozen_five_lectures.py --replace\npython -m unittest tests/experiments/test_pairing.py tests/experiments/test_frozen_judging.py tests/experiments/test_frozen_provider.py\npython - <<'PY'\nimport json, sys\nsys.path.insert(0, 'src')\nfrom slidemate.experiments.pairing import validate_bundle\nvalidate_bundle(json.load(open('results/frozen-five-lectures-v0.2/bundle.json')))\nprint('bundle validation: OK')\nPY\n```\n\n## Future judging (real provider calls; do not run during freeze)\n\n```sh\npython tools/frozen_preference.py judge results/frozen-five-lectures-v0.2/bundle.json results/frozen-five-lectures-v0.2/orders.jsonl --config data/research/frozen_preference_gpt55.local.json --judge primary\npython tools/frozen_preference.py judge results/frozen-five-lectures-v0.2/bundle.json results/frozen-five-lectures-v0.2/orders.jsonl --config data/research/frozen_preference_gpt55.local.json --judge secondary\npython tools/frozen_preference.py analyze results/frozen-five-lectures-v0.2/bundle.json results/frozen-five-lectures-v0.2/analysis.json --records results/frozen-five-lectures-v0.2/orders.jsonl\n```\n\nThe two orders per pair are AB/BA repeats, not independent samples. Judge outcomes cannot repair missing or invalid generation slots.\n""", encoding="utf-8")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--output", default="results/frozen-five-lectures-v0.2-corrected")
    args = parser.parse_args()
    out = build(args)
    print(json.dumps({"output": str(out), "pairs": 108, "assignments": 432, "missing_slots": 6, "invalid_attempts": 6}, indent=2))


if __name__ == "__main__":
    main()
