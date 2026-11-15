# Bounded research and evidence reconciliation

Inspection date: 2026-11-15, Asia/Shanghai. Historical evidence dates remain
attached to their original records. This pass collects evidence for review;
it does not rank models, construct a shortlist, or select an experimental setup.

The [working criteria](../../docs/research/model-selection.md) are versioned
unchanged, including their working status and original 2026-11-14 date. Their
SHA-256 at the start of this pass was
`d2e69a5f5335adaca4a901b6dd6d63433379d462445f707f5a3a4a3d478e3a4b`.
Claims and discovery leads in that historical document are not fresh source
verification; each research stream records its own opened sources and dates.

Streams retain separate evidence, search logs, limitations and file ownership:

- [A — university](A-university/): reuse catalog evidence and investigate official documentation gaps.
- [B — publishers](B-publishers/): publisher-documented exact versions, aliases and capabilities.
- [C — evaluations](C-evaluations/): evaluator-produced results and source-reported settings.
- [D — papers](D-papers/): methods/appendix/author-config model use by agent role.

Candidate collections use schema version 2. Other evidence records are research
observations, not executable model configurations or combined candidate lists.
Unknown identities and unsupported fields remain explicit; accompanying notes
preserve information the schema cannot express. An identifier appearing in two
streams is a cross-reference opportunity, not an additional model version.
Historical paper backbones are distinguished from current publisher candidates.

The coordinator handles shared files, validation, review, and stream-grouped
commits. Agents edit only their assigned stream directory. The evidence remains
separate; no consolidated roster or composite score is produced here.

Private files, campus images, credentials, local paths and lecture material stay
outside Git. Existing private reference `C1-campus-catalog-crop` retains its
previously computed digest and inspection dates. No model calls, endpoint
probes, paid API requests, staff messages, or releases are part of this pass.

## Coverage and concentration

B records ten distinct publisher-listed model/version IDs across seven
publishers. They are not ten independently verified immutable checkpoints:
preview/alias resolution, pinning guarantees and access limits remain explicit.
OpenAI, Anthropic and Google each account for two records; DeepSeek, Z.ai,
Mistral AI and Alibaba Cloud each account for one. Thus six of the ten records
come from the first three publishers, while no one publisher exceeds two.
These are coverage counts from B, not quality weights or an experimental roster.

A preserves one unresolved campus offering; it does not add a confirmed distinct
version. C records nineteen observations from two evaluator organisations:
ten AA display-version observations and nine Text Arena rows, plus two method
records. Repeated effort settings and observations across evaluators are not
additional model versions. Exact evaluated API snapshots remain unverified;
the Qwen generation mismatch and DeepSeek date mismatch remain unresolved.

D screens eight related papers, with methods/appendix inspection for seven
and four separately sourced author-config observations. Six of those seven
methods-inspected papers mention an OpenAI model in at least one generation,
judging, or baseline role. That is concentration in this bounded literature
sample, not market share, independent replication, or a reason to select a model.
EducationQ remains a methods-access lead rather than a model-role extraction.

## Review and validation

The [independent source cross-check](source-cross-check.md) reopened a bounded
sample of B/C/D originals. It found no substantive correction, and prompted a
paper-section locator improvement and an explicit distinction between current
displayed index version and historical execution version. It does not certify
all records or establish deployment equivalence.

[Validation results](validation-results.json) record checks on 2026-11-15.
Both A and B candidate collections pass schema v2 and Python checks with an
explicit cutoff, no EXAMPLE opt-in, and no warnings. C passes v2 evidence-envelope
checks and local B-reference checks; D passes observation-provenance/date/status/
URL/local-paper-reference sanity checks. C/D are not candidate collections and
are not presented as having passed the full candidate contract. No schema or
validator was changed, and no validation failure was hidden by deleting evidence.
The existing validator regression suite passed all 142 tests; whitespace and
release-boundary checks also passed. These are local checks, not model measurements.

Remaining blockers: readable current university catalog/access and material
terms; exact evaluated deployment/request settings; independent evidence for
unmatched releases; complete terms/budgets; paper/code version discrepancies;
and EducationQ's methods PDF size limit. The criteria remain working and no
shortlist, cross-stream score, combined roster, model call or release is produced.


## Verification and reconciliation follow-up — 2026-11-15

The initial validation narrative above is historical. Maintained offline checks
now live in `scripts/validate_research.py`, with focused mutation tests and CI
coverage; [reproduction and limits](validation.md) describe the contract. A/B
source records and all historical source dates are preserved. C gains explicit
method references; D gains separately dated commit-pinned observations without
replacing moving-URL retrieval history. No candidate schema redesign occurred.

All four D static author-config claims are confirmed in the newly pinned files.
Original retrieved-byte equivalence and paper-run commits are unknown. D07's
model-switch helpers can change static defaults. Paper/code role and sampling
discrepancies remain visible; no historical experiment is reconstructed.

The [correspondence map](correspondence.yaml) connects A–D by source ID, scoped
relationship, supporting evidence and unresolved differences, retaining unmatched
records and prose-only discovery leads. B/C matches remain tentative labels;
A's campus alias is unresolved; DeepSeek 1017 versus 20260910 and Qwen4 versus
Qwen3.8 remain different-version observations. Historical papers supply at most
family context for current B models. There are no confirmed exact-version
cross-stream deployment links and no ranking or shortlist.

Remaining blockers: current campus identity/access/material terms; evaluator
API snapshots, request overrides, execution versions and comparison populations;
external evidence for unmatched releases; D02/D05 identity discrepancies,
D06/D07 paper-run linkage, and D08 methods access. No budget calculation or model
call was made. Scientific protocol review remains separately pending in
[PR #7](https://github.com/Sholpan1no/slidemate-westlake/pull/7); this evidence
work does not resolve or approve that protocol. Stop for review before screening.

Local verification for this follow-up: Python 3.13, `tests/models` **183 passed**;
research CLI and strict A/B validation with cutoff 2026-11-15 returned no
diagnostics; dependency consistency, release boundaries and whitespace passed.
A semantic comparison to d98e6ca confirmed that every original C/D field remains
unchanged after removing only new method/pin metadata; A/B, criteria and candidate
schema are byte-identical. Remote CI is a separate check on the pushed head.
