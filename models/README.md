# Candidate collection format

This directory supplies a collection contract, not a model roster or ranking.
The two records in `candidates.example.yaml` are marked `EXAMPLE`. All model
facts remain `unknown`; role assignments demonstrate syntax only.

The versioned working research criteria are at
[`docs/research/model-selection.md`](../docs/research/model-selection.md).
Their working status is preserved; versioning does not approve a selection.
The first bounded research pass is indexed in [`research/README.md`](research/README.md).

Install the optional validation tools and run entirely offline after installation:

```sh
python -m pip install -e '.[models,test]'
python scripts/validate_candidates.py models/candidates.example.yaml --allow-examples --strict
python -m pytest tests/models
```

`candidates.schema.yaml` uses JSON Schema Draft 2020-12. Each factual candidate
field is an evidence envelope containing `claim`, `status`, `source_kind`,
`source_url`, `private_artifact`, `retrieved_on`, `source_type`,
`evaluation_setting`, and `notes`. This gives
identity, access, modality, context, pricing, and terms claims the same
provenance requirements as the four criterion evidence blocks. Each block is
a nonempty list so independently produced sources can be recorded separately.
`id`, `record_type`, and `proposed_roles` are collection metadata, not model
capability assertions. No selection or ranking fields are provided.

Use the literal string `unknown` for missing facts, URLs, dates, settings, or
notes. An unknown claim must have status `unknown`. Known claims require explicit
public or private provenance and an ISO `YYYY-MM-DD` retrieval date. Record the
actual date when opening a source; retain historical dates for existing evidence.

In schema version 2, source locators have three mutually exclusive forms:

- `source_kind: public_http`: `source_url` is an absolute HTTP(S) URL without
  credentials, `private_artifact: unknown`, and `retrieved_on` is a known date.
- `source_kind: private_artifact`: `source_url: unknown`; `private_artifact` is an
  object with `evidence_ref`, `sha256`, `inspected_on`, and `description`;
  `source_type` is one of the existing classifications other than `unknown`;
  `retrieved_on` is the original inspection date. The description identifies
  the custodian and enough non-sensitive context for an authorized reviewer to
  locate the artifact by reference, without a local path, credential, or file copy.
- `source_kind: unknown`: both locators are `unknown` and the claim must be
  `unknown`. This is not an escape hatch for known claims lacking provenance.

Private evidence references use 3–128 ASCII letters/digits/dot/underscore/colon/
hyphen, start with a letter, and cannot be the sentinel `unknown`. Digests are
exactly 64 lowercase hexadecimal characters, computed from the actual inspected
file bytes. `inspected_on` records the inspection associated with that digest;
it cannot precede original `retrieved_on`. Reinspection does not overwrite an
earlier retrieval date. Changed bytes require a new evidence reference. Within
one collection, Python rejects one reference associated with different digests.
Description content requires human review; length/path checks cannot establish
that an authorized reviewer can actually find the file.

For example, compute a SHA-256 locally with `shasum -a 256` on the inspected
artifact and record only the digest, reference, dates, and safe description.
The validator **does not open private artifacts or recompute/verify digests**.
It checks metadata structure and consistency only. A valid digest string does
not prove file possession, source authenticity, claim support, current deployment
identity, account access, or permission to submit lecture material. Private
artifacts and a custodian's reference-to-location mapping remain outside Git.

By default, the validator checks date syntax and calendar validity only; it never
reads the system clock. Pass `--as-of YYYY-MM-DD` to reject known retrieval dates
and private inspection dates strictly after that explicit cutoff (the cutoff
itself is allowed). Unknown dates remain subject to the normal claim/provenance
requirements. This cutoff does not
restrict release dates or pricing dates. It validates provenance structure, not
whether a source was actually opened or supports a claim.

String fields hold the sourced wording. `modalities.claim` is a list of strings
or `unknown`; `context_limit.claim` is a positive integer token count or
`unknown`. Describe input/output and deployment limitations in the notes.
`release_date.claim` is an ISO date or `unknown`. Preserve uncertain or
partial release dates in notes rather than fabricating a full date.
`pricing.fact` is a string evidence envelope; record currency, billing units,
input/output/cache/reasoning distinctions and serving route in the claim and
notes. `pricing.pricing_date` separately records the rate's effective/as-of
date and is required to be known for a known price claim. Missing rates stay
`unknown`, never zero. No rates or model names are supplied here.

Exact model IDs must be unique across records, regardless of serving route or
role. Multiple unknown identities are allowed because they assert no identity.
Keep reasoning effort, tools, inference budget, prompts/harness, comparison
population, and uncertainty in `evaluation_setting` and notes. Duplicate IDs
are errors. Common effort suffixes/query parameters generate warnings, including
possible variants counted separately; `--strict` treats warnings as failures.
This is a heuristic for review, not proof that two deployment IDs are equivalent.
Aliases without recognizable effort markers still require source inspection.

EXAMPLE records are rejected by default. Use `--allow-examples` explicitly for
fixtures, as in the command above; they still receive all structural, provenance,
identity and optional cutoff checks. This flag does not authorize real collection.

For machine-readable diagnostics:

```sh
python scripts/validate_candidates.py models/candidates.example.yaml --allow-examples --as-of 2026-11-14 --format json
```

JSON output is one object on stdout with `diagnostics` and `exit_code`, with no
text preamble. Each diagnostic contains `code`, `severity` (`error` or `warning`),
`record_id` (null when unavailable), `path` (a JSON Pointer; empty for the document
root), and `message`. Codes use `schema.<keyword>` for JSON Schema violations;
other codes are `example.not_allowed`, `source.invalid_url`, `date.after_as_of`,
`identity.duplicate_candidate_id`, `identity.duplicate_model_id`,
`identity.possible_effort_variant`, `identity.possible_effort_duplicates`,
`source.inspection_before_retrieval`, `source.private_ref_conflict`,
`source.private_path`, `version.unsupported`, `input.read`, `input.yaml`,
`schema.load`, and `cli.arguments`. Use codes and paths
for automation, not message text. JSON Schema messages may change with dependency
versions. Diagnostics sort errors before warnings, then by path, code, record ID
(null as empty), and message. Identical inputs and arguments produce identical
results in the same validator/dependency environment, regardless of date,
timezone, or hash seed. Validation never rewrites the input files.

Text output remains the default: readable diagnostics go to stderr, with a
success line on stdout when validation passes. Exit codes in either format:

- `0`: validation passed (warnings are allowed unless `--strict` is set).
- `1`: invalid candidate data, malformed/duplicate-key YAML, disallowed examples,
  or warnings under `--strict`. Strict mode preserves warning severity in output.
- `2`: invocation errors, an unreadable input file, or a schema-loading error.

The Python helper `validate_candidates` returns `(errors, warnings)` as lists of
these diagnostic dictionaries. Its optional `as_of` argument is a `datetime.date`;
`allow_examples` defaults to false. The old `today` argument is removed. The
candidate file schema is version 2.

## Version compatibility and migration

Version 2 is a breaking provenance-only change; model identity, pricing and role
settings keep their previous shapes. The validator accepts only version 2 and
returns `version.unsupported` for other declared versions. It never silently
upgrades or edits input. Version 1 schema/data remain available in Git history.

To migrate a version 1 collection explicitly:

1. Preserve claims, statuses, source classifications and historical dates.
   Add `source_kind: public_http` and `private_artifact: unknown` for existing
   sourced HTTP(S) records; keep their original URLs and dates.
2. For genuinely unsourced unknown claims, add `source_kind: unknown` and
   `private_artifact: unknown`; retain the unknown URL/date representation.
3. For private sources, inspect the actual file, compute its digest, assign a
   stable evidence reference and safe locator description, and record that
   inspection date. Preserve the original inspection date in `retrieved_on`.
   Do not invent a digest or change a known claim to unknown merely to migrate.
   If the file is unavailable, report the blocker and retain validation failure.
4. Set `schema_version: 2`, review the migrated evidence, and validate. This PR
   migrates the example and pilot collections. Their data model is otherwise
   unchanged. CI validates the pilot without `--allow-examples` and needs no
   private artifact access; this intentionally does not verify its file digest.

```sh
python scripts/validate_candidates.py models/candidates.pilot.yaml --as-of 2026-11-15 --strict --format json
```

No validator command opens source URLs or invokes a model API. Keep credentials,
private endpoints, lecture materials, and campus screenshots outside Git.

## Research observation checks

The separate C/D records and cross-stream correspondence map have an offline
checker; it reuses the v2 evidence definitions, strict YAML loader and provenance
checks without treating observations as candidate configurations:

```sh
python scripts/validate_research.py --as-of 2026-11-15
python -m pytest tests/models -q
```

See [research validation](research/validation.md) for coverage and limits.
