# Experiments

This page describes how the paper's computational evaluation (Section 4) maps onto `slidemate.experiments`, what a run produces, and how to read the outputs.

## Pipelines

| Pipeline | Unit of work | Row kind | Metrics |
|---|---|---|---|
| `authoring` | one lecture × condition × repeat → `core.pipelines.author_deck` | `authoring` (one row per generated question) | `authoring_metrics` after judging |
| `baseline_authoring` | one lecture × baseline × repeat → `experiments.baselines` | `authoring` with `baseline` set | same |
| `judge` | one authoring row → LLM judge (and a second judge when configured) | `judgment` (joined back as `items.judged.jsonl`) | coverage, claims, Bloom, ratings, pairwise; `judge_agreement` |
| `judge_sanity` | one authoring row → planted-defect probes | `judge_sanity` | hit rate per check, pass/fail gate |
| `simulate` (alias `baseline_tutoring`) | one lecture × condition × repeat × concept × student | `simulate` | `simulate_metrics`, `simulator_checks` |
| `practice` | one dataset record × condition → the Assessor | `practice` | `assessor_vs_human` (κ_w per language) |
| `judge_calibration` | all `annotations.jsonl` rows | `judge_calibration` | judge vs adjudicated labels |
| `assessment_agreement` | supplied labels | `assessment_agreement` | human/model κ, abstentions, false-understood |

A **unit** is the resume granularity: finished units are listed in `units.<shard>.jsonl`, and a rerun of the same `--run-id` skips them. `--shard i/n` assigns units round-robin to Slurm array tasks; `slidemate merge <run dir>` concatenates `items.*.jsonl` and `calls.*.jsonl` and recomputes `metrics.json`.

## Conditions and policies

`core.policy.AuthoringPolicy` and `PracticePolicy` hold every design choice. `ABLATIONS` names the paper's conditions:

| Name | Overrides | Paper |
|---|---|---|
| `full` | none | SlideMate |
| `no_critic` | `authoring.critic_enabled=False` | −Critic |
| `no_bloom` | `authoring.bloom_targeting=False` | −Bloom |
| `no_open` | `authoring.open_questions=False` (multiple choice) | −Open |
| `no_catalog` | `authoring.use_catalog=False` (draft from slide windows) | −Catalog |
| `no_evidence` | `authoring.evidence_spans=False` | −Evidence |
| `no_try_first` | `practice.try_first=False` | −Try-first |
| `no_feedback` | `practice.feedback=False` | −Feedback |
| `answer_first` | both practice flags off | Answer-first control |
| `uninformative` / `mismatched` | `practice.feedback_mode` | simulator controls |

`authoring.kinds` selects the question kinds per concept (default: explain, apply, counterexample, contrast, diagnose; `CLASSIC_KINDS` gives the three of the first draft); metrics report `by_kind` breakdowns for the paper's secondary analysis of question kinds. `use_images` / `max_images` on either policy attach the concept's slide images to the agents (a vision provider is required; the Curator always works from text, notes and transcript). A config's `conditions` map names to an ablation name or an object `{"authoring": {...}, "practice": {...}}`. The policy of every condition is written to the run manifest, and `AuthoringPolicy.sha()` is stored with each bank.

For the `simulate` pipeline the condition name also selects the tutoring condition: SlideMate and its practice variants use `PracticeRunner`; `restudy`, `tutor_prompt`, `learnlm` and `notebooklm` are the baselines of Section 4.2. All tutoring conditions except Restudy and NotebookLM pose SlideMate's questions (`bank: "raw"` authors them once per lecture and seed, cached; `bank: "reviewed"` uses `bank.json`).

## Simulated students

`experiments.simulate` implements Section 4.3: a persona (`experiments/personas/*.json`), an optional seeded misconception from `instructor.json`, a pretest on the concept's held-out items (concepts the student already answers perfectly are skipped), the study session, a posttest with only the session in context, and normalized gains `g = (post − pre) / (1 − pre)` for retention and transfer. The judge scores held-out answers against the instructor's reference answer. Detection uses the Assessor's named misconception for SlideMate conditions and the judge for baselines; seeding is checked with the judge (`judge_expresses`); every hint turn is checked for leakage (`judge_leakage`). `metrics.simulator_checks` evaluates the three guards of the paper (gains above both controls, ≥80 % of seeded students express the misconception, correlation with human gains via `human_correlation`).

## Judge and statistics

`experiments.judge.Judge` wraps the `judge-*.v1.txt` prompts: concept matches (coverage; `keyword_matches` gives the lower bound), Bloom level, FActScore-style claims, four 1–5 ratings, pairwise preference run in both orders (disagreement counts as a tie), misconception identification, held-out answer scores and hint leakage. `calibration()` computes κ (categorical), quadratic-weighted κ (ordinal) or Krippendorff's α (ratings) against adjudicated labels and reports whether the 0.6 gate passes. `metrics.ppi_corrected` applies prediction-powered inference. Two further guards make the judge accountable without annotation: the `judge_sanity` pipeline plants defects with known labels (definition rewrites, contradicting sentences, leaked hints, off-topic questions, named vs generic feedback, degraded pairs, reference answers) and reports the judge's hit rate per check; a `second_judge_provider` from another model family labels the same items in the `judge` pipeline and `metrics.judge_agreement` reports κ/α between the two judges. `stats.py` provides Mann–Whitney U with Vargha–Delaney Â12, cluster bootstrap CIs over lectures, the sign test, Wilcoxon signed-rank with rank-biserial r, Spearman's ρ, macro-F1 and Holm correction.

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
