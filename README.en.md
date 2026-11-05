# SlideMate: Turning Lecture Slides into Useful Practice

**Read the lecture. Explain your reasoning. Revise before revealing the answer.**

[Quick start](#quick-start) · [User guide](docs/user-guide.md) · [Architecture](docs/architecture.md) · [Paper and implementation](docs/research.md) · [API](docs/api.md) · [中文](README.zh-CN.md)

SlideMate is a research prototype that turns lecture materials into guided practice. It brings slide reading, instructor-reviewed questions, free-text attempts, and feedback into one browser workspace. Students work next to the lecture they are studying; instructors manage their materials and review the practice built around them.

The accompanying manuscript, *SlideMate: Turning Lecture Slides into Useful Practice*, is by **Sholpan Amankeldi, Wenjia Jiang, and Chi Zhang**, AGI Lab, Westlake University. This repository implements parts of its design. The manuscript is a draft; its placeholder results do not establish completed experiments or learning gains. The [implementation audit](docs/research.md) documents the correspondences and remaining gaps.

## Why SlideMate?

A correct AI-assisted homework answer does not, by itself, show that a student understands a concept. When an assistant supplies the solution immediately, students can finish an exercise without explaining why the solution holds. Instructors also lose an opportunity to see where the reasoning breaks down.

SlideMate investigates whether an assistant grounded in the instructor's own lecture can make practice more useful: ask students to construct an answer, identify what their attempt supports, and guide revision before showing a worked explanation. Its research design connects four learning-science principles to concrete behavior:

- **Retrieval practice:** require an attempt before assistance.
- **Self-explanation:** ask students to explain, apply, or challenge an idea in their own words.
- **Revised Bloom taxonomy:** target the cognitive process a question requires, including application and evaluation.
- **Formative assessment:** use criterion-level feedback and staged hints to guide the next attempt.

These principles motivate the design. Their effects on learning still need to be measured.

## Research design: authoring and practice

The paper proposes five agent roles in two phases, with instructor review before students see the questions.

**Before class**, a **Curator** extracts concepts and supporting evidence from slides, speaker notes, and optional aligned transcripts. A **Questioner** drafts explanation, application, and counterexample questions with reference answers, rubric criteria, and anticipated misconceptions. A **Pedagogy Critic** checks grounding, cognitive demand, and diagnostic value, and requests revisions. The instructor reviews the concept catalog and question bank before release.

**During practice**, an **Assessor** checks a student's free-text attempt against the rubric and identifies missing reasoning or a misconception. A **Tutor** uses that assessment to offer staged assistance and invite revision before a worked explanation. Progress summarizes practice outcomes rather than estimating latent mastery.

This is the paper's proposed methodology. The current implementation provides a reviewed question-bank workflow and a separate, on-demand visual pipeline with five versioned role prompts. The complete before-class draft–critique–revise loop, configurable Bloom mixture, aligned-transcript pipeline, and seven paper ablations are not implemented. Ordinary slide Q&A answers directly; try-first behavior belongs to the practice workflows.

## What you can run

- **In-context lecture augmentation:** preview and insert one evidence-linked AI explanation beside an existing slide; edit, regenerate, move, save and reopen without modifying originals.

- **Student workspace:** real local account sessions, course search/filtering, lecture navigation, presenter view, English/Chinese controls, text/region annotations, browser-local progress and discussion composition. Interface language switching does not translate lecture content.
- **Teacher workspace:** owned courses, PDF/PPTX upload, static slide previews, draft/publish/hide/scheduling, order and title changes, slide notes, anonymized question activity and answer flags. Several course tabs and student/discussion management remain placeholders.
- **Slide assistant:** current-page text questions through an explicitly connected university account; no implicit use of a maintainer key. Provider errors preserve drafts. Current-page text context is not image understanding.
- **Reviewed-bank practice (`/api/learning`):** source-quote checks, instructor review, open tasks, criterion assessment, two reviewed hints, explanation gates and separate optional records/sharing. Explore mode is an explicit alternative to try-first.
- **Visual Socratic prototype (`/api/socratic`):** Curator → Questioner → Critic at start, then Assessor → Tutor → Critic per accepted attempt. This is on-demand visual practice, not the paper's full before-class authoring loop. It requires a vision-capable operator provider and is disabled in university mode.
- **Offline demonstrations and research tools:** eigenvector geometry with explicitly uncertain assessment, an optional scripted determinant rehearsal, versioned prompt hashes, consent-declaration dataset validation, and agreement metrics over supplied labels. Synthetic fixtures are never study results.

The release includes four example courses with seven self-contained HTML lectures. Externally supplied lecture PDFs, their extracted text/images, local overrides, the paper draft, student databases and the internal Diffusion deck are excluded. Upload a lecture you have permission to use; no original files are removed from the source project.

## In-context lecture augmentation

Open an existing lecture and select **Add explanation**. Teachers and students can ask for an explanation, simplification, derivation, worked example, schematic, comparison or custom clarification. Each request produces **exactly one additional slide** using the selected original slide, nearby slides, full lecture text/notes, the account role and an optional learning objective. Review the preview and quoted evidence, then explicitly confirm insertion before or after an original slide, including between two originals. There is no separate Slide Studio page or presentation project.

AI additions use the lecture viewer's academic theme, MathJax and presenter controls. Original IDs, content and relative order remain intact. Additions are stored separately in account-private SQLite overlays, with source-slide/placement links, optimistic version checks and 20-step persisted undo/redo. Edit title, points, formula and notes; regenerate with natural-language instructions; move, reorder or delete additions; save and reopen the same lecture. Manual changes keep source references and are marked for review. Regeneration preserves the saved slide until its replacement preview is confirmed.

Generation reuses the existing server AI mode: an account-bound university connection in university mode, or the already configured server-side operator provider in operator mode. University mode never falls back to an operator key. Lecture-text/notes transfer requires explicit consent. Structured output and exact source quotes are checked, followed by a separate model review and at most one adjustment/review. No new dependencies or configuration values are required.

Limits: 200 original pages, 80,000 source characters, 50 additions per account/lecture, one pending preview, 20 undo/redo states and a 2 MiB overlay/history cap. Existing course upload limits still apply. No OCR or image understanding is added; PDF/PPTX mathematics must be reviewed. Schematics represent supported relationships rather than reproducing original figures. Quote matching and model review do not guarantee factual accuracy. If source text/notes change, saved additions are retained but hidden and locked against that changed revision. Legacy studio project rows remain untouched; automatic migration is not provided. Live model quality remains unverified.

The panel visibly credits [Westlake-AGI-Lab / Auto-Slides](https://github.com/Westlake-AGI-Lab/Auto-Slides). Its architectural ideas informed this independent implementation; no reference code or prompts are copied. See [workflow, architecture and limits](docs/slide-generation.md) and run `npm run test:augmentation` for the browser acceptance test using an explicit mocked provider. All work remains local; no commit, push or deployment is authorized.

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

## Quick start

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

### Walk through the demo

1. **Read as a student.** Sign in as DEMO2026, find a course, and open a lecture. Navigate, inspect notes, or annotate text. EN/中文 changes controls, not lecture content.
2. **Review as an instructor.** Sign in as 202400000, manage a course, and upload a permitted PDF or PPTX. Inspect the draft and publish explicitly. PPTX needs LibreOffice; both formats produce static slides.
3. **Connect AI explicitly, if needed.** Open Xiaoxi and connect your own university Private Token. This is optional for reading and course management; connecting probes inference and may use quota.

See the [user guide](docs/user-guide.md) for privacy boundaries, practice, and troubleshooting.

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

- `PPT_AI_MODE=university` is the default for students. Supported model aliases are `deepseek-flash`, `glm-flash`, `Qwen`; the endpoint is fixed in the adapter. The interface uses complete non-streaming Chat Completions responses. Images/visual practice are disabled. There is no operator-key fallback; course Q&A enforces this mode; augmentation follows the configured server AI mode.
- `PPT_AI_MODE=operator` enables the legacy standalone-deck Responses workflow with `OPENAI_API_KEY`, `OPENAI_API_BASE`, `OPENAI_MODEL`. A vision-capable model is necessary for visual practice. The inherited model default is an application setting, not a guarantee of account availability or provider compatibility. Configure the provider explicitly and restart. This mode is for the standalone deck, not student course serving.
- `WORKSPACE_AUTH_DB` and `CLASSROOM_DATA_DIR` select private persistence. Uploads live in `lecture-files/` beside the account database. Back them up together. `LIBREOFFICE_BIN` can select the converter; `LECTURE_UPLOAD_MB` defaults to 40 (maximum 200 slides).
- Host/network allowlists, quotas, university session limits, anonymization and separate research settings are described in [configuration](docs/configuration.md). Rate limits count HTTP transactions, not internal agent calls or money.

## Reproducibility and verification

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

SlideMate is independently organized from [Westlake-AGI-Lab/westlake-html-presentation](https://github.com/Westlake-AGI-Lab/westlake-html-presentation), not a GitHub fork. SlideMate names the research system; Xiaoxi / 小西 names the assistant and workspace. Supplied content and brand assets are preserved. No project license is assigned: the paper's license is TBD and the owner has not selected one. Do not treat source availability as an open-source license grant. Third-party notices remain alongside vendor files; university marks and supplied assets do not imply endorsement. See [attribution and provenance](NOTICE.md). The repository is private pending the owner's publication and licensing decisions.

## Citation

Manuscript supplied by the authors: Sholpan Amankeldi, Wenjia Jiang, and Chi Zhang. *SlideMate: Turning Lecture Slides into Useful Practice*. Draft, AGI Lab, Westlake University. Publication venue, year, URL, DOI and license are not established by the supplied manuscript. Do not cite placeholder evaluation values. A provisional BibTeX entry is in [`CITATION.bib`](CITATION.bib); replace it when the authors provide final publication metadata.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md). Keep domain logic independently testable, validate provider outputs at boundaries, keep README.md (Chinese), README.en.md (English), and README.zh-CN.md (Chinese compatibility copy) aligned, and update prompt hashes when changing prompts. Document implemented behavior and pending research separately. Never submit keys, private lectures, student responses or generated account files in issues or pull requests.
