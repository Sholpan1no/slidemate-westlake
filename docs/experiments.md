# Experiments

Paper preference starts with [the frozen v3 reproduction](protocol/reproduction.md), not the legacy judge pipeline below. Scientific decisions are [pending: Wenjia](protocol/pending-wenjia.md).

This page describes how the computational evaluation (Section 4) maps onto `slidemate.experiments`, what a run produces, and how to read the outputs.

## Pipelines

| Pipeline | Unit of work | Row kind | Metrics |
|---|---|---|---|
| `authoring` | one lecture × condition × repeat → `core.pipelines.author_deck` | `authoring` (one row per generated question) | `authoring_metrics` after judging |
| `baseline_authoring` | one lecture × baseline × repeat → `experiments.baselines` | `authoring` with `baseline` set | same |
| `judge` | one authoring row → LLM judge (and a second judge when configured) | `judgment` (joined back as `items.judged.jsonl`) | coverage, claims, Bloom, ratings, pairwise; `judge_agreement` |
| `judge_sanity` | one authoring row → planted-defect probes | `judge_sanity` | hit rate per check, pass/fail gate |
| `practice` | one dataset record × condition → the Assessor | `practice` | `assessor_vs_human` (κ_w per language) |
| `judge_calibration` | all `annotations.jsonl` rows | `judge_calibration` | judge vs adjudicated labels |
| `assessment_agreement` | supplied labels | `assessment_agreement` | human/model κ, abstentions, false-understood |

A **unit** is the resume granularity: finished units are listed in `units.<shard>.jsonl`, and a rerun of the same `--run-id` skips them. `--shard i/n` assigns units round-robin to Slurm array tasks; `slidemate merge <run dir>` concatenates `items.*.jsonl` and `calls.*.jsonl` and recomputes `metrics.json`.

## Conditions and policies

`core.policy.AuthoringPolicy` and `PracticePolicy` hold every design choice. `ABLATIONS` includes the following authoring conditions used in the paper:

| Name | Overrides | Paper |
|---|---|---|
| `full` | none | SlideMate |
| `no_critic` | `authoring.critic_enabled=False` | −Critic |
| `no_bloom` | `authoring.bloom_targeting=False` | −Bloom |
| `no_open` | `authoring.open_questions=False` (multiple choice) | −Open |
| `no_catalog` | `authoring.use_catalog=False` (draft from slide windows) | −Catalog |
| `no_evidence` | `authoring.evidence_spans=False` | −Evidence |

`authoring.kinds` selects the question kinds per concept (default: explain, apply, counterexample, contrast, diagnose; `CLASSIC_KINDS` gives the three of the first draft); metrics report `by_kind` breakdowns for the paper's secondary analysis of question kinds. `use_images` / `max_images` on either policy attach the concept's slide images to the agents (a vision provider is required; the Curator always works from text, notes and transcript). A config's `conditions` map names to an ablation name or an object `{"authoring": {...}, "practice": {...}}`. The policy of every condition is written to the run manifest, and `AuthoringPolicy.sha()` is stored with each bank.

## Tutoring-baseline decision

Tutoring baselines (Restudy, Tutor prompt, LearnLM and NotebookLM tutoring) leave the paper; NotebookLM question generation stays.
Simulated-student evaluation is excluded by the supervisor's brief.
The existing tutoring implementations in `experiments/simulate.py` require a student session, and Restudy produces no feedback for a fixed-answer comparison.
The tracked data contains only a README and the test fixtures contain no frozen student-answer feedback benchmark; the current pairwise judge compares questions, not feedback.
A feedback comparison therefore has no existing frozen input set or compatible evaluation pipeline, so we make no tutoring superiority or learning-gain claims.

Consequences applied: remove `experiments/configs/simulate_tutoring.json`; remove its paper table entries and practice-ablation claims in `README.md` and `experiments/configs/README.md`; remove student-provider defaults from the provider template; remove simulation pipelines, conditions and gain claims from this page's paper design.
Simulation code, personas and tests remain legacy research utilities outside the paper; references in `docs/data.md` and `experiments/README.md` are flagged accordingly.
No manuscript or result tables are tracked here; external paper tables must omit tutoring-baseline rows, gains, detection/leakage comparisons and simulation-derived practice-ablation claims.

## Judge and statistics

`experiments.judge.Judge` wraps versioned `judge-*.vN.txt` prompts (pairwise uses v2): concept matches (coverage; `keyword_matches` gives the lower bound), Bloom level, FActScore-style claims, four 1–5 ratings, pairwise preference run in both orders (disagreement counts as a tie), misconception identification, held-out answer scores and hint leakage. `calibration()` computes κ (categorical), quadratic-weighted κ (ordinal) or Krippendorff's α (ratings) against adjudicated labels and reports whether the 0.6 gate passes. `metrics.ppi_corrected` applies prediction-powered inference. Two further guards make the judge accountable without annotation: the `judge_sanity` pipeline plants defects with known labels (definition rewrites, contradicting sentences, leaked hints, off-topic questions, named vs generic feedback, degraded pairs, reference answers) and reports the judge's hit rate per check; a `second_judge_provider` from another model family labels the same items in the `judge` pipeline and `metrics.judge_agreement` reports κ/α between the two judges. `stats.py` provides Mann–Whitney U with Vargha–Delaney Â12, cluster bootstrap CIs over lectures, the sign test, Wilcoxon signed-rank with rank-biserial r, Spearman's ρ, macro-F1 and Holm correction.

## Outputs

```
results/<experiment>/<run-id>/
  manifest.json          provenance (git, config sha, prompt hashes, provider, params, seeds, conditions, Slurm ids, usage, cost, latency)
  config.resolved.json   the config after ${VAR} expansion
  items.jsonl            rows (see experiments/schemas.py); items.judged.jsonl for judge runs
  items.<shard>.jsonl    per-shard files (an unsharded run writes items.main.jsonl and the merged items.jsonl)
  calls.jsonl            one line per model call: tag, request/prompt/image hashes, params, latency, usage, cached, status
  units.*.jsonl          finished units (resume log)
  metrics.json           per-condition metrics with cluster-bootstrap CIs; call summary
  report.md              slidemate report <run dir>
```

`slidemate report run1 run2 ...` prints one Table-1-style Markdown table across runs.

## Caching and determinism

Every call is keyed by provider description, model, decoding parameters, prompt text and inputs (images by digest) and stored as append-only JSONL shards under `$SLIDEMATE_CACHE/<model>/`. Repeats use `seed + repeat`, so the ten runs of the paper are ten distinct cache keys; `--no-cache` disables caching for sampling studies. Failed or truncated calls are never cached.

## Paper pairwise preference and human validation

Use [the frozen contract](protocol/contract-v1.md) and [executable reproduction](protocol/reproduction.md). Selection is frozen before labels; no lecture-level fallback exists in that path. Reports are saved-record JSON, with per-opponent tie-half preference, explicit missingness, shared-valid judge agreement and fixed-output human agreement. See [verification](protocol/verification.md).

The legacy `Judge.pairwise` v2, modulo bank pairing, adjudicated two-order human preference and kappa acceptance gate remain compatibility-only. They are not paper reproduction steps. Unrelated assessment/non-preference calibration behavior remains unchanged; the paper human path uses preassigned primary labels and independent overlap with no substitution or preference gate.

## Changed paper-design locations

- `docs/experiments.md`: paper pipeline/condition lists, tutoring decision, removed simulation claims, pairwise and calibration protocols.
- `experiments/configs/simulate_tutoring.json`: removed from the paper configs.
- `experiments/configs/_provider_defaults.json` → `_provider_defaults.json.template`: removed student-provider block; marked a non-runnable template so every remaining JSON config loads.
- `experiments/configs/README.md`: removed simulation table/pipeline/provider entries, flagged the legacy `simulate.questions_per_lecture` budget key, and documented the pairwise list and baseline input.
- `experiments/configs/judge_authoring.json`: all four authoring opponents plus completed-baseline input.
- `experiments/configs/judge_calibration.json`: explicitly includes preference calibration.
- `README.md`: removed simulated-tutoring table and practice-ablation claims; flagged retained utilities and removed tutoring-baseline paper claims.
- `docs/data.md`, `experiments/README.md`: flagged retained simulation references as outside the paper; documented preference annotations in the former.

Follow-up audit corrections: `docs/hpc.md` removes the deleted tutoring-config command and supplies the baseline input for judging; `docs/research.md` distinguishes the earlier draft from current evaluation; `docs/modules.md` flags legacy capabilities; `README.md` specifies five paper authoring ablations and marks remaining simulation references as outside the paper.
`docs/study.md` flags the legacy simulation-correlation analysis as excluded; `docs/glossary.md` distinguishes the five paper authoring ablations from retained practice variants and flags simulation and tutoring-baseline entries as excluded.

## Issue #3 frozen preference path (draft)

Paper preference uses `tools/frozen_preference.py` and the versioned
[protocol contract](protocol/contract-v1.md). Legacy `judge`/calibration paths
are retained for compatibility and are not paper preference evidence.
Freeze before labels; archive the bundle and independent order JSONL together.
See [offline reproduction](protocol/reproduction.md) and
[manuscript dependency](protocol/manuscript-sync.md). No formal run before
research review and an agreed resource cap.
