# Experiment configurations

Each JSON config is one experiment of the paper; `_provider_defaults.json.template` is a non-runnable provider-block template. Paths are relative to this directory; `${VAR:-default}` reads the environment. Run with `slidemate run --config experiments/configs/<name>.json` (or `slidemate eval <name>`); results land in `$SLIDEMATE_RESULTS/<name>/<run-id>/` (default `results/`).

| Config | Pipeline | What it measures |
|---|---|---|
| `assessment_agreement.json` | agreement on supplied labels | human/model κ, abstentions, false-understood (no model calls) |
| `ci_mock.json` | authoring with a mock provider | end-to-end check used in CI |
| `authoring_full.json` | SlideMate authoring | question bank for every lecture, 10 seeds |
| `authoring_multimodal.json` | authoring with and without slide images | effect of multimodal input (vision provider) |
| `authoring_ablation.json` | authoring under the five authoring ablations | −Critic, −Bloom, −Open, −Catalog, −Evidence |
| `baselines_authoring.json` | Plain LLM, Bloom-CoT, NotebookLM import | question-generation baselines; Auto-Slides is an auxiliary slide tool |
| `plain_llm_20x4x26.json` | Plain LLM only | prepared DeepSeek run on the frozen 20-lecture corpus: four independent generations of 26 English short-answer questions per lecture, with source page images; no generation has been run |
| `plain_llm_list_pilot_upenn_20.json` | Plain LLM pilot | 20 open questions from the 91-page lecture in `~/Desktop/list`; checks the largest image input before the full run |
| `plain_llm_list_20x104.json` | Plain LLM full run | one request for 104 English open questions per PDF in `~/Desktop/list` |
| `judge_authoring.json` | LLM judge over a finished authoring run (`input`) | coverage, claims, Bloom, ratings, pairwise |
| `judge_sanity.json` | planted-defect checks of the judge on a finished run (`input`) | the judge's hit rate per metric kind, no annotation needed |
| `practice_calibration.json` | the Assessor over annotated real answers | κ_w vs adjudicated labels |
| `judge_calibration.json` | judge over `annotations.jsonl` | κ/α for the judge gate |

Providers: `provider` is the system model (vLLM on a GPU node or a cloud endpoint), `judge_provider` a model from a different family, `second_judge_provider` a third family for inter-judge agreement. Set `SLIDEMATE_BASE_URL`, `SLIDEMATE_MODEL`, `SLIDEMATE_API_KEY`, `SLIDEMATE_JUDGE_BASE_URL`, `SLIDEMATE_JUDGE_MODEL` or pass `--provider-base-url/--model` on the command line.

## Config keys

| Key | Meaning |
|---|---|
| `name`, `description`, `pipeline` | the experiment; `pipeline` ∈ authoring, baseline_authoring, judge, judge_sanity, practice, judge_calibration, assessment_agreement |
| `lectures`, `decks` | directories (or globs) of ingested decks; `lectures` are expected to carry `instructor.json`, `decks` may not. Paths are relative to this directory |
| `languages` | fallback language for rows without a deck; the deck's own language (set at ingest) always wins |
| `repeats`, `seed` | runs per lecture and condition; the decoding seed of repeat *i* is `seed + i` |
| `provider`, `judge_provider`, `second_judge_provider` | model endpoints (`kind`, `base_url`, `model`, `api_key_env`, `timeout_s`, `supports_json_mode`, `text_only`, `extra_body`); `kind: mock` with `script` for tests |
| `params` | `GenerationParams`: `temperature`, `top_p`, `seed`, `max_tokens`, `json_mode`, `stop` |
| `conditions` | name → ablation name or `{"authoring": {...}, "practice": {...}}` overrides of the policies |
| `baselines` | question-generation baselines for `baseline_authoring` |
| `simulate` | `questions_per_lecture` only (legacy key name for the baseline-authoring budget; no simulated students in the paper) |
| `bank` | `raw` (author once per lecture and seed), `reviewed` (the lecture's `bank.json`), or a path to a bank file |
| `dataset` | `assessment.jsonl` for `practice` and `assessment_agreement` |
| `input` | a finished run directory for `judge` and `judge_sanity` |
| `judging` | `pairwise_opponent`: non-empty unique list of the four authoring baselines (strings rejected); `pairwise_input`: completed baseline run or items.jsonl |
| `prompts` | per-role prompt file overrides (`{"questioner": "questioner.v1.txt"}`) |
| `cache`, `output` | `enabled`/`dir`; `dir`/`run_id`; relative paths resolve against this directory |
| `limits` | `max_items` |
| `pricing` | `prompt_per_1k`, `completion_per_1k` for the cost estimate |

Environment variables used by the shipped configs: `SLIDEMATE_DATA`, `SLIDEMATE_RESULTS`, `SLIDEMATE_CACHE`, `SLIDEMATE_BASE_URL`, `SLIDEMATE_MODEL`, `SLIDEMATE_API_KEY`, `SLIDEMATE_JUDGE_BASE_URL`, `SLIDEMATE_JUDGE_MODEL`, `SLIDEMATE_JUDGE_API_KEY`, `SLIDEMATE_JUDGE2_BASE_URL`, `SLIDEMATE_JUDGE2_MODEL`, `SLIDEMATE_JUDGE2_API_KEY`, `SLIDEMATE_JUDGE_INPUT`, `SLIDEMATE_PAIRWISE_INPUT`.

Simulated-student evaluation and tutoring baselines are excluded from the paper; `simulate_tutoring.json` was removed. See [the decision and pairwise/calibration protocols](../../docs/experiments.md). The simulation code remains a legacy utility.
