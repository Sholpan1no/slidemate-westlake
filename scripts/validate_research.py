#!/usr/bin/env python3
"""Offline structural checks for the bounded research records; no factual verification."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker

# Support both direct CLI invocation and import from tests.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.validate_candidates import (
    ROOT, SCHEMA_PATH, load_yaml, validate_candidates, validate_evidence_sources,
)

FILES = {"A": "A-university/candidates.yaml", "B": "B-publishers/candidates.yaml",
         "C": "C-evaluations/evidence.yaml", "D": "D-papers/evidence.yaml",
         "map": "correspondence.yaml"}
RELATIONSHIPS = {"exact-version", "tentative-label", "different-version", "family-only"}


def load_documents(root):
    return {key: load_yaml(root / name) for key, name in FILES.items()}


def validate_research(documents, *, as_of=None):
    """Return deterministic errors. Never read the clock, sources or private artifacts."""
    errors = []

    def error(path, message):
        errors.append({"path": path, "message": message})

    def required(record, fields, path):
        if not isinstance(record, dict):
            error(path, "expected mapping")
            return False
        for field in fields:
            if field not in record:
                error(path + "/" + field, "required field")
        return all(field in record for field in fields)

    def rows(doc, key, path):
        value = doc.get(key) if isinstance(doc, dict) else None
        if not isinstance(value, list) or not value:
            error(path + "/" + key, "expected nonempty list")
            return []
        return value

    def enum(value, choices, path):
        if not isinstance(value, str) or value not in choices:
            error(path, "expected one of " + ", ".join(sorted(choices)))

    def text(value, path):
        if not isinstance(value, str) or not value.strip():
            error(path, "expected nonempty text")

    def dates(value, path):
        if isinstance(value, dict):
            for k, v in value.items():
                p = path + "/" + k
                if k.endswith(("_on", "_date")) and v != "unknown":
                    try:
                        if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                            raise ValueError()
                        parsed = date.fromisoformat(v)
                        if as_of is not None and parsed > as_of:
                            error(p, "date after explicit cutoff")
                    except (ValueError, TypeError):
                        error(p, "expected ISO calendar date or unknown")
                dates(v, p)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                dates(v, path + "/" + str(i))

    schema = load_yaml(SCHEMA_PATH)
    envelope = Draft202012Validator({"$ref": "#/$defs/evidence", "$defs": schema["$defs"]},
                                   format_checker=FormatChecker())

    def provenance(item, path):
        problems = list(envelope.iter_errors(item))
        for problem in problems:
            error(path + "/" + "/".join(map(str, problem.absolute_path)), problem.message)
        if not problems:
            for problem in validate_evidence_sources({"evidence": item}, as_of=as_of):
                error(path + problem["path"].removeprefix("/evidence"), problem["message"])

    groups = {}
    ids = {}
    for stream in ("A", "B"):
        doc = documents.get(stream)
        e, w = validate_candidates(doc, as_of=as_of)
        for problem in e + w:
            error(stream + problem["path"], problem["message"])
        groups[stream] = rows(doc, "candidates", stream)
    c, d = documents.get("C"), documents.get("D")
    for doc, stream, kind, date_key in [(c, "C", "external_evaluation_observations", "inspection_date"),
                                        (d, "D", "paper_role_observations", "inspected_on")]:
        if required(doc, ["artifact_type", date_key], stream):
            enum(doc["artifact_type"], {kind}, stream + "/artifact_type")
        dates(doc, stream)
    if isinstance(c, dict) and c.get("candidate_collection") is not False:
        error("C/candidate_collection", "must be false")
    groups["methods"] = rows(c, "methods", "C")
    groups["observations"] = rows(c, "observations", "C")
    groups["papers"] = rows(d, "papers", "D")
    groups["configs"] = rows(d, "author_config_observations", "D")
    # IDs must be unique across all streams and within each group.
    for group, records in groups.items():
        for i, record in enumerate(records):
            p = f"{group}/{i}"
            if not required(record, ["id"], p):
                continue
            rid = record["id"]
            if not isinstance(rid, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9._:-]*", rid) or rid == "unknown":
                error(p + "/id", "expected stable non-unknown ID")
            elif rid in ids:
                error(p + "/id", "duplicate source ID " + rid)
            else:
                ids[rid] = record

    def group_ids(group):
        return {r["id"] for r in groups[group] if isinstance(r, dict) and isinstance(r.get("id"), str)}

    def ref(value, targets, path, unknown=False):
        if not isinstance(value, str) or (value not in targets and not (unknown and value == "unknown")):
            error(path, "unresolved reference")

    for group in ("methods", "observations"):
        for i, record in enumerate(groups[group]):
            p = f"{group}/{i}"
            fields = ["evidence"] if group == "methods" else [
                "evidence", "reported_model_label", "scope", "b_candidate_ref", "match_status", "method_ref", "result"]
            if not required(record, fields, p):
                continue
            provenance(record["evidence"], p + "/evidence")
            if group == "observations":
                text(record["reported_model_label"], p + "/reported_model_label")
                enum(record["scope"], {"evaluator_version_label"}, p + "/scope")
                enum(record["match_status"], {"supported", "partial", "unknown", "contradicted"}, p + "/match_status")
                ref(record["b_candidate_ref"], group_ids("B"), p + "/b_candidate_ref", unknown=True)
                ref(record["method_ref"], group_ids("methods"), p + "/method_ref")
                required(record["result"], ["metric", "version", "execution_date"], p + "/result")
                if record["b_candidate_ref"] == "unknown" and record["match_status"] != "unknown":
                    error(p + "/match_status", "unknown B reference requires unknown match status")
    for group in ("papers", "configs"):
        for i, record in enumerate(groups[group]):
            p = f"{group}/{i}"
            if not required(record, ["source_url", "retrieved_on", "source_type", "source_kind", "private_artifact",
                                     "status", "source_location", "evaluation_setting", "notes"], p):
                continue
            # D's record-level provenance applies to the whole observation.
            fact = {key: record[key] for key in ("source_url", "retrieved_on", "source_type", "source_kind",
                                                 "private_artifact", "status", "evaluation_setting", "notes")}
            fact["claim"] = record.get("claim", record.get("title", record["source_location"]))
            provenance(fact, p)
            text(record["source_location"], p + "/source_location")
            if group == "papers":
                required(record, ["title", "reported_roles", "publication_status"], p)
            else:
                if required(record, ["paper_ref", "pinned_verification"], p):
                    ref(record["paper_ref"], group_ids("papers"), p + "/paper_ref")
                    pin = record["pinned_verification"]
                    if required(pin, ["source_url", "commit", "sha256", "retrieved_on", "claim_check", "paper_run_linkage", "earlier_bytes_match"], p + "/pinned_verification"):
                        for key, n in [("commit", 40), ("sha256", 64)]:
                            if not isinstance(pin[key], str) or not re.fullmatch("[0-9a-f]{" + str(n) + "}", pin[key]):
                                error(p + "/pinned_verification/" + key, "invalid digest")
                        original_url = record["source_url"]
                        expected = original_url.replace("/main/", "/" + str(pin["commit"]) + "/") if isinstance(original_url, str) else None
                        if pin["source_url"] != expected or not isinstance(original_url, str) or "/main/" not in original_url:
                            error(p + "/pinned_verification/source_url", "pin must preserve repository and file path")
                        enum(pin["claim_check"], {"confirmed", "partial", "contradicted"}, p + "/claim_check")
                        enum(pin["paper_run_linkage"], {"unknown"}, p + "/paper_run_linkage")
                        enum(pin["earlier_bytes_match"], {"unknown"}, p + "/earlier_bytes_match")
                        provenance({**fact, "claim": pin.get("verification_notes", "unknown"),
                                    "source_url": pin["source_url"], "retrieved_on": pin["retrieved_on"]}, p + "/pinned_verification")
    mapping = documents.get("map")
    dates(mapping, "map")
    covered, map_ids = set(), set()
    for i, link in enumerate(rows(mapping, "links", "map")):
        p = f"map/links/{i}"
        if not required(link, ["id", "source_ids", "relationship", "identity_scope", "supporting_evidence", "unresolved_differences"], p):
            continue
        if not isinstance(link["id"], str) or link["id"] in map_ids:
            error(p + "/id", "invalid or duplicate link ID")
        else:
            map_ids.add(link["id"])
        enum(link["relationship"], RELATIONSHIPS, p + "/relationship")
        for field in ("identity_scope", "supporting_evidence", "unresolved_differences"):
            text(link[field], p + "/" + field)
        refs = link["source_ids"]
        if not isinstance(refs, list) or len(refs) < 2 or any(not isinstance(v, str) for v in refs):
            error(p + "/source_ids", "expected at least two source IDs")
            continue
        if len(set(refs)) != len(refs):
            error(p + "/source_ids", "duplicate reference")
        for value in refs:
            ref(value, ids, p + "/source_ids")
        covered.update(refs)
    for i, record in enumerate(rows(mapping, "unmatched", "map")):
        p = f"map/unmatched/{i}"
        if required(record, ["source_id", "reason"], p):
            ref(record["source_id"], ids, p + "/source_id")
            text(record["reason"], p + "/reason")
            if isinstance(record["source_id"], str):
                if record["source_id"] in covered:
                    error(p + "/source_id", "already covered or duplicated")
                covered.add(record["source_id"])
    for missing in sorted(set(ids) - covered):
        error("map", "source absent from links/unmatched: " + missing)
    return sorted(errors, key=lambda item: (item["path"], item["message"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "models/research")
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args(argv)
    try:
        errors = validate_research(load_documents(args.root), as_of=args.as_of)
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
        print(json.dumps({"exit_code": 1, "diagnostics": [{"path": "input", "message": str(exc)}]}, sort_keys=True))
        return 1
    print(json.dumps({"exit_code": int(bool(errors)), "diagnostics": errors,
                      "limits": "Structural checks only; no source or deployment verification."}, sort_keys=True))
    return int(bool(errors))

if __name__ == "__main__":
    raise SystemExit(main())
