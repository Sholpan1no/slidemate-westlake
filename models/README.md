# Candidate collection format

This directory supplies a collection contract, not a model roster or ranking.
The two records in `candidates.example.yaml` are marked `EXAMPLE`. All model
facts remain `unknown`; role assignments demonstrate syntax only.

The supplied working research criteria are at `docs/research/model-selection.md`
in the author's workspace; this change does not publish that separate draft.

Install the optional validation tools and run entirely offline after installation:

```sh
python -m pip install -e '.[models,test]'
python scripts/validate_candidates.py models/candidates.example.yaml --strict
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
The validator rejects invalid/future retrieval dates. It validates provenance
structure, not whether a source was actually opened or supports a claim.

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

No validator command opens source URLs or invokes a model API. Keep credentials,
private endpoints, lecture materials, and campus screenshots outside Git.
