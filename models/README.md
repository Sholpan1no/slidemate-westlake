# Candidate collection format

This directory supplies a collection contract, not a model roster or ranking.
The two records in `candidates.example.yaml` are marked `EXAMPLE`. All model
facts remain `unknown`; role assignments demonstrate syntax only.

The supplied working research criteria are at `docs/research/model-selection.md`
in the author's workspace; this change does not publish that separate draft.

Install the optional validation tools and run entirely offline after installation:

```sh
python -m pip install -e '.[models,test]'
python scripts/validate_candidates.py models/candidates.example.yaml --allow-examples --strict
python -m pytest tests/models
```

`candidates.schema.yaml` uses JSON Schema Draft 2020-12. Each factual candidate
field is an evidence envelope containing `claim`, `status`, `source_url`,
`retrieved_on`, `source_type`, `evaluation_setting`, and `notes`. This gives
identity, access, modality, context, pricing, and terms claims the same
provenance requirements as the four criterion evidence blocks. Each block is
a nonempty list so independently produced sources can be recorded separately.
`id`, `record_type`, and `proposed_roles` are collection metadata, not model
capability assertions. No selection or ranking fields are provided.

Use the literal string `unknown` for missing facts, URLs, dates, settings, or
notes. An unknown claim must have status `unknown`. Known claims require an
absolute HTTP(S) source URL and an ISO `YYYY-MM-DD` retrieval date, even when
their status or source type is `unknown`. Record today's date when actually
opening a source; retain historical retrieval dates for existing evidence.
By default, the validator checks date syntax and calendar validity only; it never
reads the system clock. Pass `--as-of YYYY-MM-DD` to reject known retrieval dates
strictly after that explicit cutoff (the cutoff itself is allowed). Unknown dates
remain subject to the normal claim/provenance requirements. This cutoff does not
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
`input.read`, `input.yaml`, `schema.load`, and `cli.arguments`. Use codes and paths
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
candidate file schema remains version 1.

No validator command opens source URLs or invokes a model API. Keep credentials,
private endpoints, lecture materials, and campus screenshots outside Git.
