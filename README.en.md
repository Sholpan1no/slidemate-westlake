# SlideMate

**Turning lecture slides into useful practice.**

[中文](README.md) · [Quick walkthrough](docs/user-guide.md) · [Architecture](docs/architecture.md) · [Paper alignment](docs/research.md) · [API](docs/api.md) · [Verification](docs/testing.md)

SlideMate is a local research demo for lecture-grounded learning: read a slide, explain an idea in your own words, receive feedback, and revise before opening an explanation. It combines a bilingual browser workspace, instructor course management, reviewed conceptual practice, and an experimental visual Socratic pipeline.

This is an independent repository derived from [Westlake-AGI-Lab/westlake-html-presentation](https://github.com/Westlake-AGI-Lab/westlake-html-presentation), not a GitHub fork. The existing Xiaoxi student interface and supplied brand assets are preserved. “SlideMate” names the research system; “Xiaoxi / 小西” names its assistant and workspace.

> **Research status.** The supplied manuscript, *SlideMate: Turning Lecture Slides into Useful Practice*, is a draft with unresolved design choices and placeholder results. This repository is an executable prototype, not a completed reproduction of every paper claim. No learning gains, comparative scores, user-study results, acceptance, or official institutional authorization are claimed. See [the implementation audit](docs/research.md) before using it in a paper.

## Motivation and research objective

A correct AI-assisted homework answer does not establish understanding. The manuscript investigates whether lecture-grounded assistants can elicit retrieval and self-explanation, target cognitively demanding questions, and provide formative feedback before worked solutions.

Its proposed contributions are a learning-science-informed, removable-component design; a multi-agent system for instructor-reviewed, lecture-grounded practice; and computational and human evaluation. These are research objectives. The bundled code supports parts of this design, while the full ablation framework, baseline comparisons, calibrated judges, transfer study, and reported results remain unimplemented or unverified.

The paper describes five roles in two phases:

- **Authoring:** Curator extracts concepts and evidence; Questioner drafts explanation, application and counterexample questions with rubrics; Pedagogy Critic checks grounding, cognitive demand and diagnostic value before instructor review.
- **Practice:** Assessor checks free-text attempts against criteria; Tutor provides staged assistance after attempts and eventually a worked explanation.

Retrieval practice motivates try-first assistance; self-explanation motivates open answers; the revised Bloom taxonomy sets intended cognitive demand; formative assessment motivates criterion feedback. Runtime checks and model critiques do not prove that these pedagogical goals are achieved.

## What runs today

- **Student workspace:** real local account sessions, course search/filtering, lecture navigation, presenter view, English/Chinese controls, text/region annotations, browser-local progress and discussion composition. Interface language switching does not translate lecture content.
- **Teacher workspace:** owned courses, PDF/PPTX upload, static slide previews, draft/publish/hide/scheduling, order and title changes, slide notes, anonymized question activity and answer flags. Several course tabs and student/discussion management remain placeholders.
- **Slide assistant:** current-page text questions through an explicitly connected university account; no implicit use of a maintainer key. Provider errors preserve drafts. Current-page text context is not image understanding.
- **Reviewed-bank practice (`/api/learning`):** source-quote checks, instructor review, open tasks, criterion assessment, two reviewed hints, explanation gates and separate optional records/sharing. Explore mode is an explicit alternative to try-first.
- **Visual Socratic prototype (`/api/socratic`):** Curator → Questioner → Critic at start, then Assessor → Tutor → Critic per accepted attempt. This is on-demand visual practice, not the paper's full before-class authoring loop. It requires a vision-capable operator provider and is disabled in university mode.
- **Offline demonstrations and research tools:** eigenvector geometry with explicitly uncertain assessment, an optional scripted determinant rehearsal, versioned prompt hashes, consent-declaration dataset validation, and agreement metrics over supplied labels. Synthetic fixtures are never study results.

The release includes four example courses with seven self-contained HTML lectures. Externally supplied lecture PDFs, their extracted text/images, local overrides, the paper draft, student databases and the internal Diffusion deck are excluded. Upload a lecture you have permission to use; no original files are removed from the source project.

## Architecture

```mermaid
flowchart LR
    B[Browser: student / teacher / reader] --> H[HTTP routes and access checks]
    H --> A[Account and course services]
    A --> D[(Private SQLite and lecture files)]
    H --> P[Reviewed-bank / visual practice]
    P --> V[Versioned prompts and validation]
    H --> L[LLM request builder and transport]
    P --> L
    L --> U[Student university connection]
    L --> O[Explicit operator provider]
    R[Offline research CLI] --> M[Dataset validation and agreement metrics]
```

Python domain modules own state and validation; HTTP handlers route requests and enforce boundaries; model adapters own request formats and bounded transport; the browser owns presentation and local interaction state. Prompt resources preserve their versioned bytes (including whitespace); web assets and prompts ship inside the Python wheel. No frontend compilation, framework runtime, Redis, queue or speculative service layer is required. See [architecture and extension points](docs/architecture.md).

## Requirements

- Python **3.10+**, pip and a modern browser. SQLite is included with Python.
- Python dependencies: **Pillow**, **argon2-cffi**, **PyMuPDF**, declared once in `pyproject.toml`.
- Optional **LibreOffice** (`soffice`) for PPTX-to-PDF conversion; PDF upload works without it. Conversion is static, with no OCR, animations or media playback.
- Node.js **22+** and locked Playwright dependencies for frontend tests only. Optional WASI C++ tooling is separate and disabled by default.
- No model key is needed to install, sign in, manage courses, read examples, or run the offline tests. Live AI requires a suitable account/provider and server-side network access.

## Install and start

```sh
git clone https://github.com/Sholpan1no/slidemate-westlake.git
cd slidemate-westlake
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
slidemate demo workspace
```

Open **http://127.0.0.1:8784/student.html**. The private repository requires GitHub access for cloning. On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell. `python -m slidemate` is equivalent to `slidemate`; from a checkout, `python run.py` is also available.

The bootstrap creates generated passwords in `~/.local/share/slidemate-demo/demo-access.json` (private file permissions). Read that file locally; never commit it. Sign in as **DEMO2026** for the student view or **202400000** for the teacher view. Restarting with the same data directory retains accounts, uploads and course edits; it does not reset passwords or overwrite edits. Stop with Ctrl+C.

```sh
# Use a new private directory for an independent demonstration.
slidemate demo workspace --port 8794 --data-dir /tmp/slidemate-demo-state
# Optional, clearly fictional teacher activity; not enabled by default.
slidemate demo workspace --port 8794 --data-dir /tmp/slidemate-demo-state --mock-events
```

The bootstrap forces loopback, isolates provider configuration and clears inherited operator credentials. It does **not** mock AI responses. A student can explicitly connect their own university Private Token in Xiaoxi; connection itself performs an inference probe. Do not use actual campus login passwords. The token remains in server memory and is never written to config or browser storage. University text inference needs campus connectivity/VPN on the **server**, and has not been tested here with a real token.

### Separate practice demonstrations

```sh
slidemate demo eigen --output /tmp/slidemate-eigen --port 8782
# Or, stop that server first and run the scripted determinant rehearsal:
slidemate demo determinants --output /tmp/slidemate-determinants --mock --port 8781
```

Each output directory must be empty. These demos use the explicitly local classroom password `local-demo`, separate from generated workspace accounts. Eigen assessment always returns uncertain; determinant `--mock` is scripted. They demonstrate interactions, not model quality. The legacy `demo courses --output ...` command combines the eigen deck with the course shell; `demo workspace` is the recommended account-based entry.

## Configuration and real providers

`.env.example` documents settings; it is **not automatically loaded**. Export only the values you need before startup, or use `PPT_CONFIG_PATH` for a private JSON containing the supported operator settings. Environment values take precedence. The independent default config path is `~/.config/slidemate/config.json`; it does not load the parent project's private configuration.

Ordinary serving uses `slidemate serve` (loopback port 8765), with optional `--web-root`, `--deck`, `--host`, `--port`. The default deck is the bundled generic presentation, not an imported private lecture. For an explicitly configured workspace, initialize accounts with `python -m slidemate.auth --db /absolute/private/accounts.sqlite3 --password-file /absolute/private/seed.json` (JSON keys `student_password`, `teacher_password`, each at least 12 characters), then import examples using `python -m slidemate.teaching --db /absolute/private/accounts.sqlite3 --web /absolute/checkout/src/slidemate/web --seed-demo`. Use that same database in `WORKSPACE_AUTH_DB` at startup.

- `PPT_AI_MODE=university` is the default for students. Supported model aliases are `deepseek-flash`, `glm-flash`, `Qwen`; the endpoint is fixed in the adapter. The interface uses complete non-streaming Chat Completions responses. Images/visual practice are disabled. There is no operator-key fallback; catalog lectures enforce this mode even if operator mode is selected.
- `PPT_AI_MODE=operator` enables the legacy standalone-deck Responses workflow with `OPENAI_API_KEY`, `OPENAI_API_BASE`, `OPENAI_MODEL`. A vision-capable model is necessary for visual practice. The inherited model default is an application setting, not a guarantee of account availability or provider compatibility. Configure the provider explicitly and restart. This mode is for the standalone deck, not student course serving.
- `WORKSPACE_AUTH_DB` and `CLASSROOM_DATA_DIR` select private persistence. Uploads live in `lecture-files/` beside the account database. Back up them together. `LIBREOFFICE_BIN` can select the converter; `LECTURE_UPLOAD_MB` defaults to 40 (maximum 200 slides).
- Host/network allowlists, quotas, university session limits, anonymization and separate research settings are described in [configuration](docs/configuration.md). Rate limits count HTTP transactions, not internal agent calls or money.

## Verify a checkout

```sh
python -m pip check
python -m compileall -q src tests
slidemate test --suite unit
npm ci
npx playwright install chromium
PYTHON=.venv/bin/python npm run test:student
PYTHON=.venv/bin/python npm run test:workflows
slidemate test --suite browser
slidemate eval assessment_agreement --smoke
slidemate prompts
```

Tests create disposable local state and use model fixtures; no provider billing or student data is required. Node is needed for `unit`; `--suite python` runs only Python. `--suite browser` checks standalone presentation/annotation workflows. `test:student` checks real local sessions, filters and responsive layouts; `test:workflows` checks teacher upload/publication and student reading with a generated PDF. The optional C++ execution test is skipped without its separate toolchain. [Testing documentation](docs/testing.md) records actual coverage and limitations. Research commands require a source checkout; the installed wheel supports serving and demonstrations.


Region selection survives the assistant closing its panel; an actual viewport resize still cancels the selection so stale coordinates are not captured.

Teacher note drafts survive reader-frame loading and slide changes within the open lecture; save explicitly to persist them.

Completed JSON responses release student concurrency slots before the body is sent, so an immediate follow-up model switch or question does not receive a stale busy error.

## Project structure

```text
src/slidemate/
  cli.py, config.py         entry point and settings
  auth.py, teaching.py      local identity, owned courses, lecture lifecycle
  server/                  HTTP routing, asset inventory, request limits
  llm/                     request validation, operator/university transport
  classroom/               rooms, quizzes, reviewed-bank practice, supplements
  socratic.py              visual practice orchestration and explanation gates
  prompts/                 versioned prompts and SHA-256 manifest
  web/                     HTML views, reusable browser modules, vendor assets
  demos/                   workspace bootstrap and isolated practice examples
  research.py, testing.py   local evaluation and verification orchestration
tests/                     Python, Node and browser regression tests
experiments/               agreement experiment configuration and runner
docs/                      architecture, research audit, API, privacy, guides
data/                      private datasets, ignored except guidance
.github/                   CI and issue templates
```

## Limitations, privacy and release status

This is a single-process development server with SQLite and process-local sessions/quotas. It defaults to localhost. A LAN bind is **not** a public security design; public deployment requires explicit HTTPS, authentication, proxy, authorization and retention review. Ordinary remote HTTP cannot accept university tokens. Direct published lecture access follows existing per-resource policy; do not assume every published slide is private merely because the catalog requires login.

Browser annotations, progress, archives and discussions are scoped to the browser origin; they are not cross-device records and are not isolated by signed-in account. Browser changes do not edit the original lecture file. In contrast, authenticated course activity stores slide-open metadata, question text and successful AI answers in private SQLite for course owners, with no automatic retention deadline. Default anonymization hides account identifiers in teacher responses; it does not remove identifiers from storage. Reviewed-bank sharing/research consent controls do not disable this separate course activity log. See [privacy](docs/privacy.md).

Visual and reviewed-bank practice use different gates and labels. The visual path currently requires two distinct accepted attempts and a supported revision, whereas the manuscript describes a different eventual-explanation policy. The reviewed bank has two hints, not the manuscript's tentative three. The complete offline authoring/critique/revision pipeline and seven paper ablations are not implemented. Prompt/version checks, evidence validation and gates cannot establish understanding, visual accuracy, factuality or absence of answer leakage. Real model behavior, campus compatibility, comparative results and human learning outcomes remain unverified.

No project license is assigned: the paper's license is TBD and the owner has not selected one. Do not treat source availability as an open-source license grant. Third-party notices remain alongside vendor files; university marks and supplied assets do not imply endorsement. See [attribution and provenance](NOTICE.md). The repository is private pending the owner's publication and licensing decisions.

## Citation

Manuscript supplied by the authors: Sholpan Amankeldi, Wenjia Jiang, and Chi Zhang. *SlideMate: Turning Lecture Slides into Useful Practice*. Draft, AGI Lab, Westlake University. Publication venue, year, URL, DOI and license are not established by the supplied manuscript. Do not cite placeholder evaluation values. A provisional BibTeX entry is in [`CITATION.bib`](CITATION.bib); replace it when the authors provide final publication metadata.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md). Keep domain logic independently testable, validate provider outputs at boundaries, preserve bilingual documentation, and update prompt hashes when changing prompts. Document implemented behavior and pending research separately. Never submit keys, private lectures, student responses or generated account files in issues or pull requests.
