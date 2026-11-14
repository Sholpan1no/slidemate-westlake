# Experiments

This page describes how the paper's computational evaluation (Section 4) maps onto `slidemate.experiments`, what a run produces, and how to read the outputs.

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

## Pairwise authoring protocol

`judging.pairwise_opponent` is a non-empty, duplicate-free list drawn from `plain_llm`, `bloom_cot`, `autoslides_prompt`, `notebooklm`; legacy strings are rejected with a clear error.
The shipped config lists all four. Run `baselines_authoring.json` first and supply its finished run (or `items.jsonl`) as `SLIDEMATE_PAIRWISE_INPUT`; `SLIDEMATE_JUDGE_INPUT` supplies the SlideMate authoring run.
Freeze both completed runs before judging, preserve their manifests and item ids, and use matching lecture revisions, languages and repeats.
For each SlideMate row and every opponent, sort valid baseline rows by item id within lecture revision × language × repeat, sort SlideMate rows within lecture × condition × repeat, and select baseline index `SlideMate_index % baseline_count`.
This deterministic pairing balances reuse when bank sizes differ; it compares lecture-level quality because baseline generators do not reliably assign concept ids.
The pairwise judge receives the full lecture and no target concept, using `judge-pairwise.v2.txt` (questions may test different concepts); missing opponent questions fail the unit explicitly.
Baseline rows themselves are not pairwise targets. Each result records the opponent and its item id in a list; `pairwise.by_opponent` stores wins, losses, ties, decisive win rate and tie rate separately, and `pairwise_by_opponent` reports inter-judge κ.

## Preference calibration

In `annotations.jsonl`, `metric: "preference"` requires `task_a` (SlideMate question) and `task_b` (baseline question), plus `adjudicated` in `{a,b,tie}` or null.
Raters judge the same frozen pair blind in both display orders: map each display choice back to canonical a=SlideMate/b=baseline; retain an agreed canonical vote, otherwise record tie.
The model follows the identical two-order rule in `Judge.pairwise`; `orders` records display labels and `votes` records canonical labels.
`judge_calibration` invokes this judge and passes canonical labels to `judge.calibration(kind="preference")`, reusing nominal, unweighted Cohen's κ over three categories because the choices have no ordinal distance.
Null labels are pairwise omitted, invalid labels raise ValueError, and no observations or a shared single category (including all-tie) returns `value: null`, `passes: false`, never a silent NaN.
The gate remains κ ≥ 0.6; κ = (p_o − p_e)/(1 − p_e), with marginals defining p_e.
The run's `metrics.json.preference` exposes n, statistic, value, threshold and pass/fail; no calibration or experimental results are claimed here.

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
