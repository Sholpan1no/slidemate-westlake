# Module guide

One paragraph per module: what it is for, what goes in and out, and where its tests live. Read this before changing anything; the package docstrings repeat the one-line versions.

This is a code inventory, including legacy simulation, tutoring baselines, student providers and simulator metrics. Those utilities are excluded from the paper; [experiments.md](experiments.md) defines its evaluation scope.

## `slidemate.core` — the paper's system, pure Python

| Module | Purpose | In → out | Tests |
|---|---|---|---|
| `types` | Frozen dataclasses of the paper: `Deck`/`Slide` (lecture input), `Catalog`/`Concept`/`Evidence` (Curator), `Task`/`Criterion`/`Misconception`/`Option` (Questioner), `CriticVerdict`, `Assessment`/`CriterionResult`, `Hint`/`Explanation`/`Turn`/`Attempt`/`PracticeState` (practice), `AuthoredItem`/`Bank`. `to_dict`/`from_dict` make every object JSON-safe. | — | exercised by every `tests/core` suite |
| `labels` | One label vocabulary (`understood`, `partial`, `misconception`, `uncertain`, `nonattempt`; criterion `met`/`missing`/`incorrect`/`uncertain`) and the mappings from the first release's spellings. | strings → `Label` | `tests/core/test_labels.py` |
| `policy` | Every design choice as a flag: `AuthoringPolicy` (critic, Bloom targeting, open vs MCQ, catalog, evidence, kinds, images), `PracticePolicy` (try-first, feedback, hints, controls). `ABLATIONS` names the paper's conditions; the gate functions (`can_hint`, `can_explain`, `check_answer`) are pure. | condition name or overrides → policies | `tests/core/test_policy.py` |
| `prompts` | Versioned prompt files (`*.vN.txt`) with a SHA-256 manifest; `PromptSet` maps roles to files; `verify_manifest` fails on drift. Never edit a prompt in place. | role → text | `tests/core/test_prompts.py` |
| `validation`, `errors`, `images` | `field`/`model_field` (user vs model input), `parse_json`, `quote_in`; error classes without HTTP codes; image validation and JPEG re-encoding for vision prompts. | — | `tests/core/test_ingest.py`, `test_agents.py` |
| `ingest.pdf`, `ingest.html`, `ingest.transcript`, `ingest.jsonl` | Teaching artefacts → `Deck`: PDF pages with text and images (PyMuPDF), the app's HTML decks, transcripts (SRT/VTT/JSON) aligned to slides, deck directories on disk. | files → `Deck` | `tests/core/test_ingest.py`, `test_transcript.py` |
| `agents.curator`, `questioner`, `critic`, `assessor`, `tutor` | One module per agent: `build_request(...) -> Request` and `parse(...) -> typed output`. Parsing enforces the contract (verbatim quotes, Bloom levels, option counts, exact answer quotes, no leaked answers) and raises `ModelOutputError` so the caller can re-ask. `extractor` keeps the app's reviewed-bank validation. | data model → `Request`; JSON → data model | `tests/core/test_agents.py` |
| `agents.base` | `json_request`, `call_json`, `call_json_staged` (call + record usage/latency), `images_for`. | — | via pipelines |
| `pipelines.authoring` | Before class: Curator → Questioner ↔ Critic (bounded revision) → `Bank`; `-Catalog` drafts from slide windows. | `Deck`, provider, policy → `AuthoringOutcome` | `tests/core/test_authoring.py` |
| `pipelines.practice` | During practice: `PracticeRunner.start/attempt/hint/explain/give_up` over an immutable `PracticeState`; Assessor → feedback → staged hints → explanation under the policy; simulator controls. | task, answer → new state | `tests/core/test_practice.py` |

## `slidemate.llm` — model access

| Module | Purpose | Tests |
|---|---|---|
| `base` | `Request`/`Message`/`GenerationParams`/`Response`/`Usage`, `ProviderError`, the `Provider` protocol (`complete`, `health`, `describe`). | `tests/llm/*` |
| `openai_compat` | Chat Completions over urllib for OpenAI, DeepSeek, GLM, Qwen, a campus gateway or a vLLM server; retries, `json_mode`, `text_only`, bounded reads, no upstream error bodies in messages. | `test_openai_compat.py` |
| `responses` | OpenAI Responses transport used by the app. | `test_responses.py` |
| `retry`, `_http` | Backoff with `Retry-After`; shared HTTP error mapping. | `test_retry.py` |
| `cache` | Content-addressed JSONL cache shards (`CachedProvider`), replay-only mode. | `test_cache.py` |
| `recorder` | One JSON line per call (`calls.jsonl`). | `test_recorder.py` |
| `mock` | `MockProvider` scripted by request tag, for every test. | `test_mock.py` |
| `factory` | `build_provider(spec, env)` and `wrap_provider` (cache + recorder). | `test_factory.py` |

## `slidemate.experiments` — the paper's evaluation

| Module | Purpose | Tests |
|---|---|---|
| `config` | `ExperimentConfig.from_file`: pipeline, decks/lectures, providers (system, judge, second judge, student), params, conditions, simulate settings, cache/output; `${VAR:-default}` expansion; unknown keys rejected; stable hash. | `test_config.py` |
| `evalset` | `data/lectures/<id>/`: `deck.json`, `instructor.json` (concepts, misconceptions, held-out items), `bank.json`, `archive/*.jsonl`. | `test_evalset.py` |
| `runner` | `Run`: plan deterministic units, shard over Slurm arrays, resume from `units.*.jsonl`, write `manifest.*.json` with full provenance, log to `log.*.txt`. | `test_runner.py` |
| `units` | One function per unit kind: authoring, baseline authoring, simulate, practice (Assessor on human answers), judge, judge_sanity, assessment agreement, judge calibration. | `test_runner.py` |
| `merge` | Merge shard files, compute metrics, summarise calls and cost. | `test_runner.py` |
| `baselines` | Plain LLM, Bloom-CoT, NotebookLM (archived). Auto-Slides + prompt is retired; its helper remains for explicit historical reproduction. | `test_baselines.py` |
| `simulate` | `SimulatedStudent`, the tutoring conditions (SlideMate and its practice variants, Restudy, Tutor prompt, LearnLM, archived quiz), pretest → session → posttest → normalized gain. | `test_simulate.py` |
| `judge` | `Judge`: concept match, Bloom level, claims, ratings, pairwise (both orders), misconception identification, held-out scoring, leakage; `calibration` against human labels. | `test_judge.py` |
| `judge_sanity` | Planted-defect checks of the judge (known answers without annotation) and their hit-rate metrics. | `test_judge_sanity.py` |
| `metrics` | Table 1 columns per condition with cluster-bootstrap CIs, by-kind breakdowns, simulator checks, inter-judge agreement, assessor-vs-human κ. | `test_metrics.py` |
| `stats` | Standard-library statistics: κ (unweighted, weighted), Krippendorff α, Mann–Whitney U, Â12, bootstrap CIs, sign and Wilcoxon tests, Spearman ρ, macro-F1, normalized gain, PPI, Holm. | `test_stats.py` |
| `report` | Markdown tables for one run or several. | `test_report.py` |
| `dataset`, `schemas` | Consent-gated JSONL schema; the row shapes written to `items.jsonl`. | `test_dataset.py` |

## `slidemate.app` — the classroom product

Status: maintained, not the research main line. It is the vehicle for demos and the user study (practice panel, accounts, uploads, consented event logging); its model calls go through `slidemate.llm`, its reviewed question bank is the first release's two-hint design, and `app/server/app.py` is still one large handler.

`server/app.py` (HTTP routes), `classroom/` (rooms, quizzes, reviewed bank, supplements), `practice/` (visual snapshot practice and the adapters that pick a provider per request and translate core errors), `teaching.py`/`auth.py` (courses, uploads, accounts), `study.py` (de-identified export), `demos/`, `web/` (pages and legacy scripts; `web/assets/dist` is built from `frontend/`). Documentation under `docs/app/`.

## `frontend/` — built browser code

Vite + Preact. `src/lib` (api, i18n, storage), `src/practice` (the paper's practice panel: state gates, API client, components, mount), `src/entries/<page>.js` (one entry per page). `npm run build` writes `assets/dist`; tests in `tests/frontend` and `tests/browser/test_practice_panel.cjs`. See `docs/app/frontend.md`.

## Entry points and layout

`slidemate` CLI (`src/slidemate/cli.py`): `ingest`, `run`, `merge`, `eval`, `report`, `dataset`, `prompts`, `export-study`, `serve`, `demo`, `test`. `paths.py` resolves the checkout and the `SLIDEMATE_DATA/RESULTS/CACHE` directories. `experiments/configs/*.json` are the experiments; `experiments/personas/` the simulated-student personas; `slurm/` the cluster scripts; `tests/{core,llm,experiments,app,frontend,browser}` mirror the packages.

## How do I…

- **add a design choice / ablation?** A field on `AuthoringPolicy` or `PracticePolicy`, read it in the pipeline, name the condition in `ABLATIONS`, add a test under `tests/core`.
- **change a prompt?** The current files are listed in `DEFAULT_FILES` in `src/slidemate/core/prompts/__init__.py` (the Questioner uses `questioner.v2.txt`). Add `name.vN+1.txt` next to it, register `sha256sum name.vN+1.txt` in `prompts/manifest.json`, then point the role at it in `DEFAULT_FILES` or per experiment via `"prompts": {role: file}`. Keep the JSON contract the parser enforces (`core/agents/<role>.py: parse`; e.g. the Questioner parser accepts 1–6 rubric criteria and 0–4 misconceptions while the prompt asks for 2–4 and 1–3, and `questioner.v1.txt` cannot produce the contrast/diagnose kinds). Run `tests/core/test_prompts.py` and `test_agents.py`.
- **add a metric?** Compute it in `experiments/metrics.py` from `items.jsonl` rows (schemas.py), add a column in `report.py`, test with hand-built rows.
- **add a provider?** Implement the `Provider` protocol in `slidemate.llm`, register the kind in `factory.build_provider`, test with an injected opener.
- **run on the cluster?** `docs/hpc.md`.
