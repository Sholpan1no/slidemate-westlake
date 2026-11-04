# Experiment configurations

Each JSON file is one experiment of the paper. Paths are relative to this directory; `${VAR:-default}` reads the environment. Run with `slidemate run --config experiments/configs/<name>.json` (or `slidemate eval <name>`); results land in `$SLIDEMATE_RESULTS/<name>/<run-id>/` (default `results/`).

| Config | Pipeline | What it measures |
|---|---|---|
| `assessment_agreement.json` | agreement on supplied labels | human/model κ, abstentions, false-understood (no model calls) |
| `ci_mock.json` | authoring with a mock provider | end-to-end check used in CI |
| `authoring_full.json` | SlideMate authoring | question bank for every lecture, 10 seeds |
| `authoring_multimodal.json` | authoring with and without slide images | effect of multimodal input (vision provider) |
| `authoring_ablation.json` | authoring under the five authoring ablations | −Critic, −Bloom, −Open, −Catalog, −Evidence |
| `baselines_authoring.json` | Plain LLM, Bloom-CoT, Auto-Slides + prompt, NotebookLM import | question-generation baselines |
| `judge_authoring.json` | LLM judge over a finished authoring run (`input`) | coverage, claims, Bloom, ratings, pairwise |
| `judge_sanity.json` | planted-defect checks of the judge on a finished run (`input`) | the judge's hit rate per metric kind, no annotation needed |
| `simulate_tutoring.json` | simulated students under SlideMate, practice ablations, controls and tutoring baselines | g_ret, g_tr, detection, leakage |
| `practice_calibration.json` | the Assessor over annotated real answers | κ_w vs adjudicated labels |
| `judge_calibration.json` | judge over `annotations.jsonl` | κ/α for the judge gate |

Providers: `provider` is the system model (vLLM on a GPU node or a cloud endpoint), `judge_provider` a model from a different family, `second_judge_provider` a third family for inter-judge agreement, `student_provider` the small simulated-student model. Set `SLIDEMATE_BASE_URL`, `SLIDEMATE_MODEL`, `SLIDEMATE_API_KEY`, `SLIDEMATE_JUDGE_BASE_URL`, `SLIDEMATE_JUDGE_MODEL`, `SLIDEMATE_STUDENT_MODEL` or pass `--provider-base-url/--model` on the command line.
