#!/usr/bin/env python3
"""Validate candidate YAML locally. Never contacts a model or source URL."""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import yaml
from jsonschema import Draft202012Validator, FormatChecker, SchemaError


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "models" / "candidates.schema.yaml"


class StrictLoader(yaml.SafeLoader):
    """Preserve date strings and reject ambiguous duplicate mapping keys."""


StrictLoader.yaml_implicit_resolvers = {
    key: [(tag, pattern) for tag, pattern in entries
          if tag != "tag:yaml.org,2002:timestamp"]
    for key, entries in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            if key in result:
                raise ValueError(f"duplicate YAML key: {key!r}")
            result[key] = loader.construct_object(value_node, deep=deep)
        except TypeError as exc:
            raise ValueError("YAML mapping keys must be scalar values") from exc
    return result


StrictLoader.add_constructor("tag:yaml.org,2002:map", _mapping)


def load_yaml(path: Path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=StrictLoader)


def _evidence_items(value, path=()):
    if isinstance(value, dict):
        if "claim" in value:
            yield path, value
        for key, child in value.items():
            yield from _evidence_items(child, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _evidence_items(child, (*path, index))


# This heuristic only flags a possible conflation. It never rewrites an ID or
# asserts two deployments are identical. Keep effort in evaluation_setting.
EFFORT_SUFFIX = re.compile(
    r"(?:[-_:/ ](?:reasoning[-_ ]?effort[-_:= ]?|effort[-_:= ]?)?"
    r"(?:none|minimal|low|medium|high|xhigh|max)"
    r"|\s*\((?:(?:reasoning[-_ ]?effort|effort)[-_: =]+)?"
    r"(?:none|minimal|low|medium|high|xhigh|max)\))$",
    re.IGNORECASE,
)
EFFORT_QUERY = re.compile(
    r"[?&#](?:reasoning[_-]?effort|effort)=(?:none|minimal|low|medium|high|xhigh|max)$",
    re.IGNORECASE,
)


def _base_id(model_id):
    return EFFORT_SUFFIX.sub("", EFFORT_QUERY.sub("", model_id.strip()))


def _diagnostic(code, message, *, path=(), document=None, severity="error"):
    record_id = None
    if len(path) >= 2 and path[0] == "candidates" and isinstance(document, dict):
        candidates = document.get("candidates")
        if isinstance(candidates, list) and isinstance(path[1], int):
            candidate = candidates[path[1]]
            if isinstance(candidate, dict) and isinstance(candidate.get("id"), str):
                record_id = candidate["id"]
    pointer = "".join("/" + str(part).replace("~", "~0").replace("/", "~1") for part in path)
    return {"code": code, "severity": severity, "record_id": record_id,
            "path": pointer, "message": message}


def _diagnostic_key(item):
    return (item["severity"] != "error", item["path"], item["code"],
            item["record_id"] or "", item["message"])


def validate_evidence_sources(document, *, as_of=None):
    """Check schema-valid provenance envelopes without opening their sources."""
    errors = []
    private_refs = {}
    for path, item in _evidence_items(document):
        url = item["source_url"]
        if url != "unknown":
            try:
                parsed = urlsplit(url)
                valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                valid = valid and not parsed.username and not parsed.password
                valid = valid and not parsed.netloc.endswith(":")
                # Accessing port also detects malformed and out-of-range ports.
                parsed.port
            except ValueError:
                valid = False
            if not valid:
                errors.append(_diagnostic(
                    "source.invalid_url", "expected an absolute HTTP(S) URL without credentials",
                    path=(*path, "source_url"), document=document,
                ))
        retrieved = item["retrieved_on"]
        if as_of is not None and retrieved != "unknown" and date.fromisoformat(retrieved) > as_of:
            errors.append(_diagnostic(
                "date.after_as_of", f"retrieval date is after explicit cutoff {as_of.isoformat()}",
                path=(*path, "retrieved_on"), document=document,
            ))
        if item["source_kind"] == "private_artifact":
            artifact = item["private_artifact"]
            artifact_path = (*path, "private_artifact")
            inspected = date.fromisoformat(artifact["inspected_on"])
            if as_of is not None and inspected > as_of:
                errors.append(_diagnostic(
                    "date.after_as_of", f"private inspection date is after explicit cutoff {as_of.isoformat()}",
                    path=(*artifact_path, "inspected_on"), document=document,
                ))
            if inspected < date.fromisoformat(retrieved):
                errors.append(_diagnostic(
                    "source.inspection_before_retrieval", "private inspection date precedes original retrieval date",
                    path=(*artifact_path, "inspected_on"), document=document,
                ))
            ref, digest = artifact["evidence_ref"], artifact["sha256"]
            if ref in private_refs and private_refs[ref] != digest:
                errors.append(_diagnostic(
                    "source.private_ref_conflict", "one private evidence reference identifies different digests; use a new reference for changed bytes",
                    path=(*artifact_path, "evidence_ref"), document=document,
                ))
            else:
                private_refs[ref] = digest
            if re.search(r"(?:file://|(?:^|\s)(?:[/~]|[A-Za-z]:[\\/]|\.\.?[/\\])|\\\\)", artifact["description"]):
                errors.append(_diagnostic(
                    "source.private_path", "private locator descriptions must not contain filesystem paths; use a custodian and evidence reference",
                    path=(*artifact_path, "description"), document=document,
                ))

    return errors


def validate_candidates(document, *, schema_path=SCHEMA_PATH, as_of=None, allow_examples=False):
    """Return (errors, warnings), each a list of diagnostic dictionaries.

    Dates receive syntax validation only unless an explicit date cutoff is
    supplied. No system clock is consulted. Unknown IDs do not assert identity.
    Private evidence metadata is checked; private artifacts are never opened.
    """
    schema = load_yaml(Path(schema_path))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    if isinstance(document, dict) and "schema_version" in document and document["schema_version"] != 2:
        return [_diagnostic(
            "version.unsupported",
            "expected schema_version 2; migrate source_kind and private_artifact explicitly; "
            "private claims require the inspected file's digest and locator description",
            path=("schema_version",), document=document,
        )], []
    errors = [_diagnostic(f"schema.{error.validator}", error.message,
                          path=tuple(error.absolute_path), document=document)
              for error in validator.iter_errors(document)]
    candidates = document.get("candidates") if isinstance(document, dict) else None
    if not allow_examples and isinstance(candidates, list):
        for index, candidate in enumerate(candidates):
            if isinstance(candidate, dict) and candidate.get("record_type") == "EXAMPLE":
                errors.append(_diagnostic(
                    "example.not_allowed", "EXAMPLE records require --allow-examples",
                    path=("candidates", index, "record_type"), document=document,
                ))
    if errors:
        return sorted(errors, key=_diagnostic_key), []

    errors.extend(validate_evidence_sources(document, as_of=as_of))

    ids, exact_ids, bases = set(), {}, {}
    warnings = []
    for index, candidate in enumerate(document["candidates"]):
        path = ("candidates", index)
        if candidate["id"] in ids:
            errors.append(_diagnostic("identity.duplicate_candidate_id", "duplicate candidate id",
                                      path=(*path, "id"), document=document))
        ids.add(candidate["id"])
        model_id = candidate["exact_model_id"]["claim"].strip()
        if model_id == "unknown":
            continue
        if model_id in exact_ids:
            errors.append(_diagnostic(
                "identity.duplicate_model_id",
                f"duplicate exact_model_id {model_id!r}; first at candidates[{exact_ids[model_id]}]",
                path=(*path, "exact_model_id", "claim"), document=document,
            ))
        else:
            exact_ids[model_id] = index
        base = _base_id(model_id)
        if base != model_id:
            warnings.append(_diagnostic(
                "identity.possible_effort_variant",
                f"possible reasoning-effort variant in exact_model_id {model_id!r}; "
                "record effort in evaluation_setting, not as a separate model",
                path=(*path, "exact_model_id", "claim"), document=document, severity="warning",
            ))
        if base in bases and bases[base] != model_id:
            warnings.append(_diagnostic(
                "identity.possible_effort_duplicates",
                "possible reasoning-effort variants counted as separate models: "
                f"{bases[base]!r}, {model_id!r}",
                path=(*path, "exact_model_id", "claim"), document=document, severity="warning",
            ))
        bases[base] = model_id
    return sorted(errors, key=_diagnostic_key), sorted(warnings, key=_diagnostic_key)


class UsageError(ValueError):
    pass


class DiagnosticParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _as_of_date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise argparse.ArgumentTypeError("expected a calendar date in YYYY-MM-DD format")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a valid calendar date in YYYY-MM-DD format") from exc


def _report(diagnostics, exit_code, output_format, *, candidates=None):
    diagnostics = sorted(diagnostics, key=_diagnostic_key)
    if output_format == "json":
        print(json.dumps({"diagnostics": diagnostics, "exit_code": exit_code},
                         ensure_ascii=True, sort_keys=True))
    else:
        for item in diagnostics:
            record = f" ({item['record_id']})" if item["record_id"] is not None else ""
            print(f"{item['severity'].upper()} [{item['code']}] "
                  f"{item['path'] or '$'}{record}: {item['message']}", file=sys.stderr)
        if exit_code == 0:
            print(f"Valid candidate collection: {candidates}")
    return exit_code


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Retain machine-readable invocation errors, even if argument parsing fails.
    output_format = "json" if any(
        arg == "--format=json" or (arg == "--format" and argv[i + 1:i + 2] == ["json"])
        for i, arg in enumerate(argv)
    ) else "text"
    parser = DiagnosticParser(description=__doc__, prog="validate_candidates.py", allow_abbrev=False)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("--strict", action="store_true", help="also fail on reasoning-effort warnings")
    parser.add_argument("--as-of", type=_as_of_date, metavar="YYYY-MM-DD",
                        help="reject retrieval dates after this explicit cutoff (inclusive)")
    parser.add_argument("--allow-examples", action="store_true", help="allow structurally valid EXAMPLE fixtures")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="diagnostic output format")
    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        return _report([_diagnostic("cli.arguments", str(exc))], 2, output_format)
    try:
        document = load_yaml(args.candidates)
    except OSError as exc:
        return _report([_diagnostic("input.read", str(exc))], 2, args.format)
    except (ValueError, yaml.YAMLError) as exc:
        return _report([_diagnostic("input.yaml", str(exc))], 1, args.format)
    try:
        errors, warnings = validate_candidates(document, as_of=args.as_of, allow_examples=args.allow_examples)
    except (OSError, ValueError, yaml.YAMLError, SchemaError) as exc:
        return _report([_diagnostic("schema.load", str(exc))], 2, args.format)
    exit_code = 1 if errors or (args.strict and warnings) else 0
    return _report(errors + warnings, exit_code, args.format, candidates=args.candidates)


if __name__ == "__main__":
    sys.exit(main())
