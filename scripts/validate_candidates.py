#!/usr/bin/env python3
"""Validate candidate YAML locally. Never contacts a model or source URL."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import yaml
from jsonschema import Draft202012Validator, FormatChecker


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


def _evidence_items(value, path=""):
    if isinstance(value, dict):
        if "claim" in value:
            yield path, value
        for key, child in value.items():
            yield from _evidence_items(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _evidence_items(child, f"{path}[{index}]")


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


def validate_candidates(document, *, schema_path=SCHEMA_PATH, today=None):
    """Return (errors, warnings); unknown IDs do not assert a shared identity.

    Retrieval dates must be real ISO dates, not in the future. Historical
    evidence remains usable; new collection should use today's retrieval date.
    """
    schema = load_yaml(Path(schema_path))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = [
        f"{'.'.join(map(str, error.absolute_path)) or '$'}: {error.message}"
        for error in sorted(validator.iter_errors(document), key=lambda e: str(list(e.absolute_path)))
    ]
    if errors:
        return errors, []

    today = today or date.today()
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
                errors.append(f"{path}.source_url: expected an absolute HTTP(S) URL without credentials")
        retrieved = item["retrieved_on"]
        if retrieved != "unknown" and date.fromisoformat(retrieved) > today:
            errors.append(f"{path}.retrieved_on: retrieval date is in the future")

    ids, exact_ids, bases = set(), {}, {}
    warnings = []
    for index, candidate in enumerate(document["candidates"]):
        label = f"candidates[{index}] ({candidate['id']})"
        if candidate["id"] in ids:
            errors.append(f"{label}: duplicate candidate id")
        ids.add(candidate["id"])
        model_id = candidate["exact_model_id"]["claim"].strip()
        if model_id == "unknown":
            continue
        if model_id in exact_ids:
            errors.append(f"{label}: duplicate exact_model_id {model_id!r}; first at {exact_ids[model_id]}")
        exact_ids[model_id] = label
        base = _base_id(model_id)
        if base != model_id:
            warnings.append(
                f"{label}: possible reasoning-effort variant in exact_model_id {model_id!r}; "
                "record effort in evaluation_setting, not as a separate model"
            )
        if base in bases and bases[base] != model_id:
            warnings.append(
                f"{label}: possible reasoning-effort variants counted as separate models: "
                f"{bases[base]!r}, {model_id!r}"
            )
        bases[base] = model_id
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("--strict", action="store_true", help="also fail on reasoning-effort warnings")
    args = parser.parse_args(argv)
    try:
        errors, warnings = validate_candidates(load_yaml(args.candidates))
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for message in errors:
        print(f"ERROR: {message}", file=sys.stderr)
    for message in warnings:
        print(f"WARNING: {message}", file=sys.stderr)
    if errors or (args.strict and warnings):
        return 1
    print(f"Valid candidate collection: {args.candidates}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
