# Issue #3: protocol alignment strategy

Status: proposed implementation strategy, not an accepted research protocol.
Audit date: 2026-11-14 (China time, UTC+8).
Issue: https://github.com/Sholpan1no/slidemate-westlake/issues/3

## Audit scope and evidence

Three agents independently inspected matching/data provenance, judging/statistics, and documentation/paper interfaces. Matching and statistics agents then cross-reviewed the proposed architecture and the acceptance fixture.

Local checkout: `eval-pairwise`, `0e6b7f8`. Current GitHub main, read through the API: `c9964e31da07736e31907a0f91deed64bb211fab`. Both have tree `f18540bb2287768ba62336cadae97c09f2419052`, so their tracked content is identical. The local `origin/main` reference is stale. No open PR was returned; issue #3 has no comments as of this audit.

No implementation was changed, no preference labels were collected, and no paid model calls were made. This strategy file is the only intended tracked addition.

The Overleaf project URL is known, but its contents could not be retrieved through the available tools. No manuscript `.tex` source was found in this workspace. Statements about Overleaf `57ebaff` come from the issue, not a fresh paper inspection. A current source export/local checkout is required to complete paper alignment.

Existing tests: 98 judge/metrics/statistics/report unittest checks passed. A separate 18-test evalset/baseline/config/runner audit had 17 passes and one existing macOS `/var` versus `/private/var` path assertion failure at `tests/experiments/test_config.py:32`. These old tests partly encode the superseded protocol; passing them is not acceptance of #3.

## What is confirmed, and what must change

1. **Pairs are selected during judging by lecture-level sorted IDs and modulo reuse.** `src/slidemate/experiments/units.py:181–199` neither enforces a shared instructor concept/goal nor consumes a frozen pair manifest. It passes no concept to the pairwise judge.
2. **The common goal identity is missing.** `experiments/evalset.py:77–78` drops objective/evidence even though `core/types.py:191–197` supports those fields. Generated SlideMate concept IDs are not instructor IDs, and most baselines supply no concept IDs. Matching existing `task.concept_id` strings is insufficient.
3. **Context can drift.** `experiments/runner.py:172–187` loads current lectures separately from saved generation rows; judging does not check their revisions against each other. Manifests record config/prompt hashes, but not immutable input content. Resume skips unit IDs without verifying a frozen-input fingerprint.
4. **Judge input omits required stimulus.** `experiments/judge.py:37–47` omits `Task.stimulus`, so a diagnosis question can be judged without its worked example. Missing answers are not rejected by this view.
5. **Failures are coupled.** `experiments/units.py:149–161` waits for both judges before emitting a result. Secondary failure can discard primary success. `experiments/merge.py:84` assumes judgment error rows contain fields that generic runner errors lack; the resulting `KeyError` was reproduced in memory.
6. **The main metric is wrong for the agreed protocol.** `experiments/metrics.py:219–245` reports decisive-only win rate and has no preference CI or tie-source counts. The existing cluster-bootstrap utility can be reused; the preference analysis still has to be wired to it.
7. **Human preference validation uses the wrong path.** `experiments/units.py:233–263` re-judges annotation pairs and uses adjudicated labels; `experiments/judge.py:278–300` applies a kappa threshold. This must be separated from the paper preference path without removing unrelated calibration.
8. **Docs/tests preserve the old design.** `docs/experiments.md:74–88`, `docs/data.md:42`, report labels and current runner/calibration tests explicitly encode lecture pairing, adjudication and/or the preference acceptance gate.
9. **Generation opportunity and provenance are not controlled by retention alone.** Current SlideMate and baseline question counts differ. NotebookLM imports reuse the same archive across configured repeats (`experiments/baselines.py:62–83`), without proving independent generation identity. Failures can disappear when judge input is filtered to rows containing tasks.

## Scope and intended outcome

Deliver a draft PR from current main that proves the agreed evaluation end to end on synthetic data, links the corresponding paper revision, and exposes remaining research choices for Wenjia's review. Do not merge, launch formal evaluation, collect human labels, or imply protocol acceptance from passing CI.

Keep all four authoring baselines. Simulated students, tutoring-baseline comparisons, study UI, recruitment, figures and measured pilot results are outside this change. Model identities/resource caps and real-lecture execution belong to the next coordinated steps, not prerequisites for offline protocol tests.

The key separation is:

`inventory -> original candidates -> reviewed mappings -> retained sets -> frozen pairs -> independent judge-order records -> reconstructed metrics/report`

Judges never choose, rematch, rewrite or regenerate candidates. Human validation consumes the same frozen pair identities/content/context and the already-fixed judge outputs.

## Research choices to propose before the freeze

The following are proposals for the draft, not decisions already made by Wenjia.

- **Inventory and mapping:** stable concept IDs and explicit goal IDs/text, even if initially one goal per concept. Map each saved candidate to one primary goal under a written rubric; record ambiguous/unmapped cases. Mapping/review must precede preference labels and should mask source where practical. A qualified reviewer must check real lecture goals/evidence; agents cannot certify subject expertise by assigning IDs.
- **Generation inputs:** explicitly decide whether instructor goals are supplied to controllable generators or used only for post-generation mapping. This changes the evaluated treatment. Do not silently add goal conditioning to one system. Record the actual inputs and external-system exceptions.
- **Budget and selection:** predeclare generation question budgets, allowed repair/retry opportunities and a common retention cap `K` by concept/goal/independent replicate. A cap is not equal achieved coverage. Do not use judged quality or internal Critic flags to select winners. Retain weak/incorrect-but-structurally-complete outputs under the same rules across systems.
- **Pairing population:** proposed default is separate per-opponent one-to-one matching without replacement, within the exact lecture/revision/language/replicate/concept/goal stratum. Use deterministic seeded ordering. Match `min(retained_A, retained_B)`; report surplus/shortage. Allow an explicitly identified SlideMate item to appear against different opponents, but never recycle it within one opponent comparison. A common-all-opponent intersection is a different estimand and, if desired, a predeclared sensitivity analysis.
- **Eligibility:** define structural completeness precisely: complete question, reference answer containing all structurally required parts, necessary options/stimulus/assets and resolvable shared inventory evidence. A substantively wrong answer is a quality outcome, not an automatic exclusion; checking required answer parts must not become a correctness filter. Missing text is not equivalent to incorrect text. Use the same checked inventory context for both candidates; missing system-generated citations in a baseline are not by themselves an exclusion. Decide format eligibility and duplicate-content handling before outcomes; preserve all original duplicates/provenance either way.
- **Uncertainty:** proposed 95% percentile lecture-cluster bootstrap, with all repeats of one lecture in the same cluster; fixed seed/replicate count stored in protocol/config. Proposed operational values: seed 20261114, 10,000 replicates. Resample complete lecture clusters and recompute the pooled pair score, not a mean of lecture means. Use valid-contributing lecture clusters, report omitted/no-valid lectures, and propose unavailable CI with reason when fewer than two lectures contribute. Five-lecture intervals remain exploratory.

Engineering defaults that can be implemented immediately in a reviewable draft: strict schemas, explicit provenance, canonical hashes, no fallback matching, append-only results, changed-input resume rejection, independent failure isolation and `null` for undefined statistics. Wenjia reviews the scientific selection/budget/mapping/analysis policies before protocol merge or formal execution.

## Implementation sequence and review gates

### 1. Protocol contract and synthetic inventory

- Refresh main before creating `codex/eval-protocol-freeze` (or the issue's suggested branch name if preferred). Do not implement atop the stale local `origin/main` reference.
- Add a short versioned protocol defining strata, mapping/eligibility, generation and retention budgets, duplicate/reuse rules, evidence policy, retries and analysis settings.
- Extend the research instructor/evaluation schema with goal identities and preserve objective/evidence on parsing. Avoid a broad application Task/Bank migration if a research-specific layer suffices.
- Build a small fictional inventory and original candidate set with deliberately missing and incompatible cases.

Gate: required metadata round-trips, unknown/duplicate IDs are rejected, and research choices are written down rather than hidden in code.

### 2. Frozen artifacts and deterministic matching

Suggested research modules: `experiments/pairing.py` plus versioned schemas. Exact filenames are an implementation choice.

Artifacts:

- `protocol.json`: version, matching/selection/retry/analysis policies and hashes.
- `inventory.json`: source revision/language, concept/goal IDs and checked evidence.
- `candidates.jsonl`: immutable original snapshots keyed by system/generation-run/item, with archive-generation provenance and content hashes.
- `mappings.jsonl`: candidate key, assigned concept/goal, mapper/reviewer, eligibility state and reason.
- `pairs.jsonl` plus a freeze manifest: pair ID, stratum, both candidate keys and content hashes/snapshots, canonical sides, exact shared context/hash, protocol/inventory hashes and selection metadata.
- `coverage.json`: planned generation slots/calls and returned candidates, eligible/retained/matched/surplus/unmapped/missing/failed counts, grouped by system, concept/goal, lecture and independent replicate; matched/surplus counts also identify the opponent. Distinguish question-slot counts, model-call counts, candidate counts and pair counts.

Use the frozen inventory to retain strata with zero outputs. Unique candidate coverage must not inflate when one item appears against multiple opponents. Missing historical provenance is explicitly unknown, never invented from one generic failure row.

Freeze validation must reject changed content, wrong source revision/language/concept/goal, duplicate identities, absent candidates/context and illegal reuse before any provider call. Corrections create a new freeze, not a replacement of reviewed artifacts. Both judges and the later human export resolve the same `(manifest_hash, pair_id)`.

Gate: the same input content produces the same manifest under input reorder; frozen bundles validate without mutable original paths; no missing match falls back to lecture-level pairing.

### 3. Complete prompt and independently persisted judging

- Add `judge-pairwise.v3.txt`; retain v1/v2 bytes and hashes. Register the new hash and pin the paper path to the new contract.
- Render the explicit shared concept and goal, identical evidence context, complete questions, answers, options and required diagnosis stimulus/assets. Record text-only/diagram limitations instead of pretending missing visual context is complete.
- Plan/checkpoint work by pair × judge × display order. Keep pairwise preference independent of unrelated Bloom/claim/rating calls.
- Each display order is a fresh request context. Preserve every attempt and distinguish fresh acquisition, retry and cache replay. Never selectively rerun disagreements to obtain agreement. Retry invalid/transport failures only according to the bounded declared policy.
- Save prompt/request/context hashes, model identity, display mapping, raw response/artifact hash, raw label, canonical label, rationale and status/error type. A result remains linked to its frozen source even on failure.
- Resume must verify manifest, prompt, model and relevant config fingerprints; reject incompatible reuse. Handle duplicate order records through an explicit idempotency/retry policy rather than silent last-write-wins.

Reduction rules after the declared retries:

- Both orders valid and the same canonical decisive winner: retain win/loss.
- Both orders explicitly tie: `tie_source=explicit`.
- Both orders valid but canonical votes differ (including tie versus decisive): `tie_source=order_disagreement`.
- Either order unresolved/invalid: no preference label; retain all partial records and failure reason. This is not a tie.

Gate: a successful primary result survives secondary failure, a failed order preserves the successful order, and failures do not break merge/report generation.

### 4. Saved-record analysis and human interface

Per opponent and judge, report planned/frozen pairs, valid pairs, missing/invalid/failed results, W/L/T counts, W/N, L/N, T/N, both tie sources, order disagreement, unique contributing lectures, and the main score `(W + 0.5*T)/N` with the declared interval. Label `W/(W+L)` supplementary. Empty denominators are unavailable.

Avoid an all-opponent headline score: opponent-specific matched subsets differ and cross-opponent reused questions are dependent. Preference describes the matched valid subset; coverage and missingness remain separate results, not proof of general superiority.

Judge agreement joins exact shared valid pair IDs/content/context, with primary N, secondary N and shared N disclosed. Do not drop primary successes because the secondary failed or use secondary success to replace primary missingness.

For #3, provide the schema and tested analysis interface for independent-primary human labels: preassigned primary versus overlap rater IDs, assignment/pair IDs, one randomized human display order, raw/canonical choice and explicit missingness. Analyze fixed saved judge outputs; do not call judges again during human analysis. No human disagreement-to-tie conversion, adjudication replacement or kappa acceptance gate. Preserve unrelated assessment/calibration tasks.

Full rating-platform/instrument preparation, recruitment, overlap reliability/AC1 delivery and workload planning remain tracked in #5. Any unimplemented paper-promised analysis must be labeled planned until that work is verified.

Gate: copy a frozen bundle to a new directory, disable providers, and reconstruct identical counts/estimates/report from saved records alone.

### 5. Acceptance fixture, documentation and manuscript

Use seven frozen pairs against one opponent, grouped into two fictional lectures:

- Lecture A: p1 win, p2 win, p3 win, p4 explicit tie (`tie/tie`).
- Lecture B: p5 loss, p6 order-disagreement tie (canonical `a/b`), p7 primary invalid after bounded retries.
- Secondary fails on p3 but succeeds on p7. On shared-valid p1,p2,p4,p5,p6, primary labels are `[a,a,tie,b,tie]`, secondary labels `[a,b,tie,b,a]`.

Manually checkable expected results:

- Frozen pairs 7; primary valid pairs 6; W=3, L=1, T=2.
- Explicit ties 1; disagreement ties 1; primary invalid 1.
- Main score `4/6 = 2/3`; supplementary decisive-only rate `3/4`.
- W/N=1/2, L/N=1/6, T/N=1/3.
- Lecture scores are 7/8 and 1/4. Their simple average 9/16 differs from 2/3, detecting incorrect equal-lecture weighting.
- Primary p3 remains a win despite secondary failure. Secondary p7 never substitutes for primary.
- Shared-valid judge agreement N=5, raw agreement 3/5, unweighted kappa 7/17.
- Separate rejected candidates demonstrate wrong concept/goal/revision/language, missing stimulus/answer, unequal banks and absent opponents. Their counts remain visible outside the valid preference denominator.

Add meaningful tests for all issue acceptance cases plus objective/evidence parsing, content/context tampering, deterministic ordering, no replacement, empty inventory strata, archive-generation duplication, partial results, retries/duplicate records, changed-input resume, all-tie/zero-denominator cases, bootstrap determinism and offline reconstruction. Replace tests that assert superseded scientific behavior; retain valid unrelated tests.

Run relevant experiment/core suites, prompt verification, existing mock authoring/assessment smoke, new frozen-pair reconstruction smoke, syntax/package/release checks required by CI, and review `git diff --check`. App/browser suites become relevant only if their code or shared interfaces change. Record platform-specific baseline failures separately.

Update README and compatibility copies where needed, `docs/experiments.md`, `docs/data.md`, `docs/hpc.md`, config documentation/configs, prompt registry, report labels and fixtures.

Paper-to-code review map to attach to the PR:

- Section 4 population/controls -> protocol, inventory, generation budgets and external provenance.
- Section 4 matching -> mapping ledger, frozen manifest, eligibility/coverage tests.
- Section 4/Appendix judge -> v3 exact resource/hash and rendered complete input example.
- Section 4/Appendix order/failure handling -> raw records and independent persistence tests.
- Section 4 estimand/uncertainty -> saved-record analysis, fixture arithmetic and frozen bootstrap settings.
- Appendix human preference -> primary/overlap schema and descriptive analysis; remaining #5 work marked planned.
- Abstract -> no measured superiority or learning-gain claims from synthetic fixtures; distinguish implemented, planned and measured.

Gate: current Overleaf source reviewed, matching revision linked, and every claimed implemented analysis backed by a saved artifact/test. Until then, paper alignment remains incomplete.

## Agent allocation during implementation

After the shared schema/contract is reviewed:

- Matching agent owns research schema, mapping validation, frozen manifest and coverage tests.
- Judging agent owns v3 payload, independent order/judge persistence and failure/resume tests.
- Analysis agent owns saved-record statistics, reports and human-preference interface/tests.
- Root owns runner/config/merge integration, synthetic end-to-end bundle, documentation/paper alignment and final review.

Assign disjoint files where possible. Freeze API boundaries first; shared runner/schema changes are integrated sequentially by the root rather than edited concurrently. Each component is reviewed by an agent that did not implement it. All agents use the same schemas/fixture; isolated green tests do not replace the integrated reconstruction check.

## Schedule and external dependencies

Estimate, not a delivery commitment: roughly 3–5 focused implementation/review sessions after the contract is settled. Starting November 14, a working draft PR around November 16 and engineering acceptance around November 17–18 are planning targets. Paper completion depends on obtaining current sources; real inventory approval depends on qualified review. Do not claim #3 complete while either is missing.

Can proceed now: protocol draft, schemas, synthetic fixture, deterministic matching, judge persistence, metrics, tests and docs. No paid model selection or lecture permissions are needed for fictional fixtures.

External dependencies: current Overleaf sources/access; Wenjia's review of scientific choices before protocol merge/formal run; qualified goal/evidence review for real lectures. Final generator/judge identities, endpoint availability and spending cap are needed for the scored real pilot, not the offline implementation.

Suggested first GitHub progress reply (draft only; not posted):

> I will address #3 in this order: (1) versioned instructor concept/goal inventory and eligibility/selection contract, (2) deterministic frozen pair manifests with coverage accounting, (3) goal-aware v3 judging with independent order/judge persistence, (4) saved-record tie-half scores and lecture-cluster intervals, and (5) synthetic acceptance tests plus documentation/Overleaf alignment. The audit also found dropped instructor objective/evidence, omitted diagnosis stimuli and a secondary-judge failure path that can lose primary results. I will include these fixes. Current blockers to final acceptance are access to the current Overleaf sources and review of the proposed mapping, budget/reuse and uncertainty policies. Offline implementation can proceed without paid calls. Planning target: draft PR November 16, engineering review bundle November 17–18 (China time), subject to contract decisions; manuscript completion will depend on source access. I will request your protocol/paper review before merging or any formal run.
