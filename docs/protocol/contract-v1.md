# Frozen preference protocol v1

This document defines the mechanics for a reproducible demo-paper comparison.
It does not authorize a formal evaluation or certify real acquisition
comparability.

`pairing.freeze(inventory, candidates, mappings, protocol)` produces a self-contained bundle. `validate_bundle` recomputes selection and hashes before execution or reconstruction. Canonical JSON SHA-256 uses sorted keys, compact separators and UTF-8. Changes create a new freeze; older draft artifacts without the required contract must be regenerated, never mixed with current records.

## Required identities and execution settings

Inventory version and protocol version are 1. Inventory `strata` carry nonblank string `lecture_id`, `revision`, `language`, `replicate`, `concept_id`, `goal_id`, `concept`, `goal`, and exact checked text `context`. Instructor objectives and evidence survive source parsing; generated concept IDs are not assumed instructor IDs.

Protocol requires `retention_cap` (positive integer), `selection_seed`, `judges` (nonempty name-to-model mapping), registered v3 `prompt_hash`, and `retry_attempts` (1–10 total attempts/order). Synthetic defaults are two attempts and judges named primary/secondary; these names do not establish model-family independence. The registered prompt and exact model mapping are enforced at freeze, execution, resume and reconstruction, even if a record's fingerprints are recomputed.

Candidates retain `candidate_id`, `system`, `run_id`, `item_id`, `generation_id`, source lecture/revision/language/replicate, original `content`, `content_hash`, and `provenance`. Content requires nonblank scalar text `question`, `reference_answer`, and `kind`. Canonical `diagnose` (and legacy aliases) requires nonblank `stimulus`. MCQ options require at least two nonblank strings or objects with nonblank `id`/`text` and an optional boolean `correct`. Correctness is not an eligibility criterion. Candidate-controlled `required_answer_parts` cannot waive these requirements. Structured reference-answer objects are unsupported; do not rewrite historical outputs to make them eligible. Essential unsupported visual inputs are excluded explicitly.

Mappings require candidate/concept/goal IDs, mapper, reviewer, `eligible` boolean and reason codes. Eligible rows have no exclusion reasons. Ineligible rows must declare all detected structural/acquisition reasons; additional reviewed `ambiguous_goal`/`unmapped_goal` reasons are allowed. Correctness, Critic judgments and preference outcomes are not allowed exclusion codes. Qualified review of actual assignments remains necessary: a schema cannot certify subject expertise or the truth of a mapper's rationale.

## Provenance, controls and coverage

`provenance.acquisition` is `generated`, `synthetic`, `external` or `unknown`. Eligible generated/synthetic records require a nonblank `acquisition_id`. External records additionally require an archive/source digest or `reviewer_attestation`; neither an empty object nor a fresh seed certifies independence. Unknown/unproven acquisitions remain preserved but ineligible with `unknown_acquisition`. Reuse of an acquisition or archive under another generation/replicate identity is rejected. Distinct genuinely independent acquisitions may contain identical text; identity duplicates are rejected without quality selection.

Optional `generation_controls` maps system names to `input_hash`, nonnegative per-stratum `requested_slots`, nonnegative `repair_attempts`, explicit `goal_treatment` (`mapping_only` or `generation`), and optional nonblank external `exception`. Available candidate `provenance.input_hash` and ledger requested slots must agree with declarations. The validator does not run or certify a generator. `generation_comparability.status` is `unknown` when relevant inputs/controls/counts are missing, otherwise `declared_only`; neither status means proven equal achieved coverage or execution. Historical missing counts remain null. The synthetic fixture declares fictional controls and zero model-generation calls, not a measured acquisition.

`generation_ledger` entries are keyed by all six stratum identities plus system, with requested slots, generation calls and generation failures (nonnegative integers or null). Ledger-only failed systems and declared systems with no outputs remain in coverage and reports. Counts distinguish returned, eligible/ineligible, retained/cap-excluded, and matched/unmatched candidates. Unique candidate counts are separate from per-opponent reuse.

## Selection, records and analysis

A common cap applies within each exact stratum. Seeded ordering is deterministic; pair each opponent one-to-one without replacement, reporting unmatched surplus. A SlideMate candidate may appear against different opponents but never repeat within an opponent comparison. No lecture-level fallback or all-opponent headline preference exists.

The v3 payload contains shared concept and goal IDs/text, identical checked context, and both complete supplied content objects. There is no automatic full-lecture reconstruction or visual preservation. Each adapter call receives a fresh payload; the adapter must supply a fresh request context. Order records preserve raw responses/hashes, rationale, display mapping, canonical vote, model/prompt/request/context/content fingerprints, attempts and failure type (`provider_error` or `response_invalid`). Successful partial records persist independently of secondary failures and unrelated metrics. No successful/disagreeing/unfavorable outcome is selectively retried.

Two valid agreeing decisive votes produce win/loss; two valid ties produce explicit tie; differing valid votes produce order-disagreement tie. An absent order is `missing`; exhausted malformed response is `invalid`; transport/execution failure is `failed`. All unresolved pairs have no preference label. Conflicting duplicate records, noncontiguous/post-success retries, changed display mappings and incompatible execution settings are rejected; identical duplicates are idempotent.

`frozen_analysis.analyze` reconstructs all declared judges and opponents, including zero results. It reports per-opponent pooled-pair `(W+0.5T)/N`, W/L/T shares and tie sources, supplementary `W/(W+L)`, missingness and excluded lectures. Proposed bootstrap: seed 20261114, 10,000 replicates, 95% percentile interval, whole valid-contributing lectures with every repeat and repeated cluster draw retained; fewer than two contributing lectures gives an unavailable interval. Five-lecture intervals are exploratory and do not establish generalizability or correct selection bias. Per-opponent judge agreement uses exact shared valid IDs and separate denominators; the retained pooled agreement is explicitly diagnostic, not a headline preference score.

`human_preference` verifies the complete fixed saved-record analysis before mapping one display order per preassigned primary/independent overlap rater. `human_agreement` reports per-opponent/per-judge frozen, sampled, unassigned, human-valid/missing, judge-valid/unresolved and shared denominators, raw agreement and unweighted kappa without a gate. Missing primary labels remain missing; overlap labels never substitute and disagreement is not adjudicated into ties. Instrument development, recruitment, and additional analyses remain outside this implementation.
