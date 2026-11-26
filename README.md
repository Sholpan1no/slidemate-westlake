# SlideMate

**Turning lecture slides into useful practice.** Research code for the paper *SlideMate: Turning Lecture Slides into Useful Practice* (Amankeldi, Jiang, Zhang; AGI Lab, Westlake University; draft).

SlideMate is a multi-agent system that turns a lecture into practice and checks understanding before it explains. Before class, a **Curator** builds a concept catalog with verified evidence quotes, a **Questioner** drafts five kinds of open questions (explanation, application, counterexample, contrast with a neighbouring concept, diagnosis of a planted error) with rubrics and anticipated misconceptions, and a **Pedagogy Critic** reviews each draft against four learning-science checks and sends it back for revision. During practice, an **Assessor** marks each rubric criterion, labels the answer (understood, partial, misconception) and names the misconception it reveals, and a **Tutor** releases staged hints only after the student has tried, then a worked explanation. Each design choice maps to a learning-science principle and can be switched off, which gives the seven ablations of the paper.

## Storyline

The paper's thread is: **an instructor's teaching artefacts in → a series of checks of student understanding out**, with the generation of those checks grounded in educational theory and carried out by a multi-agent system. The code follows the same thread:

| Stage | Paper | Code |
|---|---|---|
| Teaching artefacts | slides with speaker notes and, optionally, an aligned lecture transcript; slide images for vision models | `slidemate ingest` (PDF/HTML → `deck.json` + page images); `--notes`; `--transcript` accepts JSON, SRT/VTT or timestamped text aligned with `--slide-times` (recordings go through ASR first, e.g. Whisper on a GPU node) |
| Grounding | Curator catalog with verified evidence quotes | `core.agents.curator`, quote check in `core.validation.quote_in` |
| Generating the checks | Questioner (five open kinds: explanation, application, counterexample, contrast with a neighbouring concept, diagnosis of a planted error; each with Bloom level, rubric, anticipated misconceptions, evidence) and Pedagogy Critic (four learning-science checks, bounded revision) | `core.agents.questioner`, `core.agents.critic`, `core.pipelines.authoring` |
| Educational theory as switches | retrieval practice, self-explanation, revised Bloom taxonomy, formative assessment; seven removable components | `core.policy.AuthoringPolicy` / `PracticePolicy`, `ABLATIONS` |
| Running the checks | Assessor (criteria, label, named misconception, feedback) and Tutor (try-first, staged hints, worked explanation) | `core.agents.assessor`, `core.agents.tutor`, `core.pipelines.practice` |
| Multimodal input | questions and feedback next to the slide | `use_images` on both policies attaches the concept's page images to Questioner, Critic, Assessor and Tutor requests (vision providers) |
| Evidence | generation quality, simulated students, user study | `slidemate.experiments` |

This repository holds three things:

- `slidemate.core` — the paper's data model, versioned prompts, agents, policies and pipelines, pure Python with no server or database.
- `slidemate.experiments` — configs, a resumable runner, baselines, LLM-simulated students, an LLM judge, metrics and statistics, built to run as Slurm job arrays on an HPC cluster.
- `slidemate.app` — the classroom web app (accounts, courses, PDF upload, the student practice UI, the instructor workspace) used for demos and the user study.

> **Status.** The manuscript is a draft with placeholder results. This code implements the system and the experiment pipelines; it ships no results, no evaluation data and no claims. See [docs/research.md](docs/research.md) for the manuscript-to-code audit and [Limitations](#limitations).

## Layout

```
src/slidemate/
  core/          types.py (Deck, Concept, Task, Assessment, PracticeState ...), labels.py, policy.py (ablation flags),
                 prompts/ (versioned prompt files + SHA-256 manifest), ingest/ (PDF, HTML, JSON decks),
                 agents/ (curator, questioner, critic, assessor, tutor), pipelines/ (authoring, practice)
  llm/           Provider protocol, OpenAI-compatible + Responses transports, retry, JSONL cache, call recorder, mock, factory
  experiments/   config.py, runner.py (lifecycle), units.py (one function per pipeline kind), merge.py, evalset.py, baselines.py,
                 simulate.py, judge.py, judge_sanity.py, metrics.py, stats.py, report.py, dataset.py, schemas.py
  app/           the classroom product (server/, classroom/, practice/, llm/, auth.py, teaching.py, courses.py, config.py, study.py, web/, demos/)
  cli.py         slidemate ingest | run | merge | eval | report | dataset | prompts | export-study | serve | demo | test
experiments/configs/   one JSON per experiment of the paper      experiments/personas/   simulated-student personas
slurm/                 setup_env.sh, run_vllm.sbatch, run_api.sbatch, merge.sbatch, build_wheels.sh
tests/                 core/ llm/ experiments/ app/ frontend/ browser/ fixtures/     docs/   README (reading order), modules, glossary, data,
                                                                                experiments, hpc, provider, study, research, architecture, testing, app/
data/ results/ cache/  private inputs, run outputs and the model-call cache (git-ignored)
```

New here? Start with [docs/README.md](docs/README.md) (reading order), then [docs/modules.md](docs/modules.md) (module guide) and [docs/glossary.md](docs/glossary.md) (paper terms ↔ code names).

## Install

Python 3.10+. The research core needs only Pillow; the app and PDF ingestion are extras.

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[app,ingest,test]"
slidemate test --suite python
```

On an Alliance cluster (Nibi), `VENV_DIR=.venv source slurm/setup_env.sh` builds the same environment from the wheelhouse with `--no-index` (see [docs/hpc.md](docs/hpc.md)).

## Quick start

```sh
# 1. Ingest lectures (PDF or HTML) into deck directories with per-page text and images.
slidemate ingest lectures/linalg-07.pdf --out data/lectures --language en \
    --notes notes.json --transcript lecture.srt --slide-times slide-times.csv   # notes and recordings are optional

# 2. Run an experiment. The CI config uses a scripted provider and needs no model.
slidemate run --config experiments/configs/ci_mock.json
slidemate report results/ci_mock/<run-id>

# 3. Run SlideMate authoring against a model (OpenAI-compatible endpoint, e.g. vLLM).
export SLIDEMATE_BASE_URL=http://127.0.0.1:8000/v1 SLIDEMATE_MODEL=Qwen/Qwen2.5-VL-7B-Instruct
slidemate run --config experiments/configs/authoring_full.json --wait-for-provider 600
```

Every run writes `results/<experiment>/<run-id>/` with per-shard `manifest.<shard>.json`, `items.<shard>.jsonl`, `calls.<shard>.jsonl` and `log.<shard>.txt`, merged into `manifest.json` (git commit, config hash, prompt hashes, provider, params, seeds, Slurm ids, usage), `items.jsonl` (one row per generated question, simulated student or assessed answer), `calls.jsonl` (every model call), `metrics.json` and `config.resolved.json`. Runs resume by skipping finished units; `--shard i/n` splits a run across a Slurm array and `slidemate merge` recombines the shards.

## Experiments of the paper

| Config | Pipeline | Measures |
|---|---|---|
| `authoring_full` | Curator → Questioner ↔ Critic | the question bank, 10 seeds per lecture |
| `authoring_ablation` | −Critic, −Bloom, −Open, −Catalog, −Evidence | generation quality per ablation (the two practice ablations are conditions of `simulate_tutoring`) |
| `authoring_multimodal` | authoring with and without slide images | effect of multimodal input (vision provider) |
| `baselines_authoring` | Plain LLM, Bloom-CoT, NotebookLM (archived) | question-generation baselines |
| `judge_authoring` | LLM judge over a finished run (`SLIDEMATE_JUDGE_INPUT=<run dir>`); a second judge family gives inter-judge agreement | coverage, claim support/contradiction, Bloom level, 1–5 ratings, pairwise wins |
| `judge_sanity` | planted-defect checks of the judge on a finished run | the judge's hit rate per metric kind, no annotation needed |
| `simulate_tutoring` | simulated students under SlideMate, −Try-first, −Feedback, Answer-first, the uninformative and mismatched controls, Restudy, Tutor prompt, LearnLM, NotebookLM | g_ret, g_tr, misconception detection, hint leakage, simulator checks |
| `practice_calibration` | the Assessor over annotated real answers | quadratic-weighted κ per language |
| `judge_calibration` | the judge over `annotations.jsonl` | the κ / α gate for using the judge |
| `assessment_agreement` | supplied labels only | inter-rater and model agreement (no model calls) |

Conditions are policy overrides, never code edits: `slidemate.core.policy.ABLATIONS` names the seven ablations plus Answer-first and the two simulator controls, and any config can override individual `AuthoringPolicy` / `PracticePolicy` fields. Statistics (Mann–Whitney U, Vargha–Delaney Â12, cluster bootstrap CIs over lectures, sign and Wilcoxon tests, Cohen's κ incl. quadratic weights, Krippendorff's α, prediction-powered inference) live in `slidemate.experiments.stats`. See [docs/experiments.md](docs/experiments.md).

**Evaluation set.** A lecture directory holds `deck.json` (from `slidemate ingest`), `instructor.json` (key concepts with keywords, misconceptions, held-out retention/transfer items), optional `bank.json` (an instructor-reviewed bank), `archive/*.jsonl` (archived NotebookLM outputs and any retained historical artifacts) and `annotations.jsonl`. Auto-Slides archives are historical, not inputs to the current baseline comparison. `tests/fixtures/decks/demo` is a two-slide example with `deck.json`, `instructor.json` and an archived NotebookLM quiz (no page images, bank or annotations); `docs/data.md` documents every file.

**Providers.** `provider` is the system model, `judge_provider` a model from a different family, `student_provider` the small simulated-student model. All speak the OpenAI Chat Completions API (cloud APIs, a campus gateway, or a vLLM server on a GPU node); every call passes through a content-addressed JSONL cache and a call recorder. See [docs/provider.md](docs/provider.md).

## The classroom app

The student practice panel of the paper's interface (question, attempt, criterion feedback, staged hints, worked explanation) is a small Preact application under `frontend/`, built with Vite into `src/slidemate/app/web/assets/dist/` and mounted into the lecture page; it currently runs the app's reviewed question bank, not yet the paper's Assessor and Tutor (see docs/app/frontend.md); see [docs/app/frontend.md](docs/app/frontend.md). `slidemate demo workspace` starts the local classroom (student and instructor workspaces, PDF upload, reviewed question bank, visual practice) at http://127.0.0.1:8784/student.html with generated credentials. `slidemate serve` serves a single deck. The app routes its model calls through the same provider abstraction and reads the practice condition for a user-study deployment from `SLIDEMATE_STUDY_CONDITION` (`full`, `no_try_first`, `no_feedback`, `answer_first`); `slidemate export-study` exports de-identified study events. Logged-in readers can also insert one source-grounded explanatory slide beside an original slide, with preview, editing and undo; see [docs/app/slide-generation.md](docs/app/slide-generation.md). Product documentation is under [docs/app/](docs/app/) and the study protocol under [docs/study.md](docs/study.md).

Auto-Slides is retained as an auxiliary tool for generating explanatory slides from students' questions and lecture context, outside question-generation baseline comparisons. The local augmentation feature is inspired by its architecture; it does not invoke the external Auto-Slides pipeline. See the [scope decision](docs/research/baseline-scope-2026-11-25.md).

## Verify

```sh
slidemate test --suite python          # core, llm, experiments and app suites (no model calls)
slidemate test --suite unit            # plus the Node checks
slidemate prompts --verify             # every prompt file matches the committed SHA-256 manifest
slidemate eval assessment_agreement --smoke
slidemate run --config experiments/configs/ci_mock.json --no-cache
```

Browser tests (`slidemate test --suite browser`, `npm run test:student`, `npm run test:workflows`, `npm run test:augmentation`) need Node 22 and Playwright and only exercise the app.

## Reproducibility

Prompt files are versioned (`*.vN.txt`) and never edited in place; `core/prompts/manifest.json` pins their hashes and `slidemate prompts --verify` checks them. A run manifest records the git commit and dirty flag, the resolved config and its hash, the prompt hashes actually used, provider and model, decoding parameters and seeds, the policy of every condition, and the Slurm job. Decoding is seeded per repeat; the cache key includes the model, parameters, prompt and inputs, so a rerun with the same seed replays without new calls and `--no-cache` forces fresh samples.

## Limitations

- No evaluation data, archived NotebookLM/LearnLM outputs, annotations or results are included; they must be collected with the instructors' permission and ethics approval.
- NotebookLM outputs are imported from archives; LearnLM is reached through a configured OpenAI-compatible endpoint. Auto-Slides is an auxiliary slide-generation reference, excluded from current question-generation baselines; its historical archives remain available for provenance.
- The paper's tutor prompt baseline paraphrases the public AI-tutor prompt of Mollick & Mollick (2023); verify the wording against the source before reporting.
- Simulated students are an imperfect proxy; the runner implements the three simulator checks of the paper but cannot replace the human study.
- The app's reviewed bank still uses the two pre-authored hints of the first release; the staged, misconception-conditioned hints of the paper live in `slidemate.core` and the experiment pipelines.

## Citation and license

See [CITATION.bib](CITATION.bib). No license has been assigned yet; the manuscript's license is to be decided by the authors. Brand assets and the derived classroom UI are described in [NOTICE.md](NOTICE.md). Contributions: [CONTRIBUTING.md](CONTRIBUTING.md).
