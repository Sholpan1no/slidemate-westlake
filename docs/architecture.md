# Architecture

Three packages with one rule: the research packages never import the app.

- `slidemate.core` — pure domain code: `types` (Deck, Slide, Catalog, Concept, Task, Assessment, PracticeState …), `labels`, `policy` (AuthoringPolicy/PracticePolicy, ABLATIONS), `prompts` (versioned files, manifest verification, `PromptSet`), `ingest` (PDF/HTML/JSON), `agents` (build_request/parse per role) and `pipelines` (`author_deck`, `PracticeRunner`). Errors are `core.errors.*` without HTTP codes.
- `slidemate.llm` — `Provider` protocol, transports, retry, mock, cache, recorder, factory.
- `slidemate.experiments` — `config`, `runner` (units, shards, resume, manifests, merge), `evalset`, `baselines`, `simulate`, `judge`, `metrics`, `stats`, `report`, `dataset`, `schemas`.
- `slidemate.app` — the classroom product. `app.practice.adapters` turns core/provider errors into `ClassroomError` and picks the provider for a request; `app.classroom.learning` and `app.server.app` call the core validators and agents.

`tests/core/test_boundaries.py` scans the import graph and fails if `core`, `llm` or `experiments` import `slidemate.app`, `sqlite3` or `http.server`, or read `os.environ`.

## Legacy app notes

### Architecture and extension guide (first release; paths are now under `src/slidemate/app/`)

The repository keeps the original browser workflows while giving the independent Python package one name: `slidemate`. The existing `PPT_*` configuration names, browser storage keys and route contracts are deliberately retained for behavioral compatibility. Distribution name: `slidemate-westlake`; console command: `slidemate`. Branding is not an authorization claim.

## Boundaries

- `cli.py` parses commands; `app/config.py` resolves environment/private JSON settings before server imports. `demos/workspace.py` creates private local accounts and deliberately isolates operator credentials. Reusing a directory preserves state.
- `app/auth.py` owns Argon2id password verification, hashed SQLite sessions and persistent failure limits. `app/teaching.py` owns course authorization, publication state, PDF processing, upload lifecycle, slide notes and question events.
- `app/server/app.py` is the integration boundary for HTTP routing, cookies and domain services. `server/static.py` uses an explicit asset inventory. `server/limits.py` owns process-local quotas. The handler is still comparatively large; further extraction should follow tested route boundaries rather than introduce generic frameworks.
- `app/classroom/state.py`, `quiz.py`, `learning.py` and `improvements.py` implement room interaction, reviewed quizzes, conceptual practice and instructor-reviewed supplements. Generation callbacks keep these services testable without network calls.
- `app/practice/socratic_sessions.py` implements the separate visual workflow. `app/llm/requests.py` validates text/images and constructs operator payloads; `app/llm/client.py` owns bounded Responses transport; `app/llm/university.py` owns campus Chat Completions and ephemeral student-token sessions. Providers for these flows come from `app/practice/adapters.py`.
- `core/prompts/` contains exact versioned text loaded through `importlib.resources`. The hash manifest is checked by tests. Existing prompt bytes are preserved; package renaming does not silently change model behavior.
- `app/web/` contains page shells and task-specific JavaScript/CSS modules. Local vendor bundles and fonts support rendering without CDNs. Assets and prompts ship as package data, so installation does not depend on the original checkout.
- The research pipelines (`slidemate.experiments`) operate on explicitly supplied data and never read classroom logs.

## Request paths

Student login → SQLite account lookup → HttpOnly session → role-directed courses/teacher page. Teacher requests recheck the account and course ownership. Account sessions, legacy classroom teacher sessions and university connections are separate mechanisms.

Course upload → magic/package checks → optional isolated LibreOffice conversion → PyMuPDF text extraction and bounded WebP rendering → private directory → Draft metadata → explicit publication. Browser notes do not rewrite the PDF. Replacement archives prior versions; current deletion also removes unshared archived upload versions, while preserving unrelated/shared files. See regression tests before changing deletion behavior.

Course question → current-slide context validation → university-session requirement → provider adapter → complete answer. A question event is persisted before inference; a successful answer updates it. Failure leaves an unanswered event. Preview mode does not create activity. Published resource access is not uniformly login-gated: inspect route policy before treating content as confidential.

Reviewed practice → reviewed source/catalog revision → written attempt → criterion labels → next reviewed hint / gated answer. Visual practice → snapshot/revision binding → Curator/Questioner/Critic → attempted answer → Assessor/Tutor/Critic → stricter explanation gate. These flows are intentionally documented separately.

## Extend without overengineering

Add a provider at the transport boundary and test request shape, response bounds, redaction, failures and cancellation. Do not expose arbitrary upstream URLs to student browsers. Add pedagogy behavior to its domain service with explicit state transitions and regression cases. Prompt changes need a new version or updated manifest and a research rationale. Add frontend behavior in the matching module, with desktop/mobile and keyboard/error-state checks. New stored data needs a retention and visibility description.

The server is single-process with SQLite plus memory-only sessions/quotas. There is no multi-worker consistency, durable queue or distributed rate limiter. Introducing these requires a demonstrated deployment need.

## Lecture augmentation boundary

`app/slides/sources.py` resolves authorized original lecture text/notes and its revision. `app/slides/pipeline.py` generates exactly one structured explanation, validates exact source quotes, calls a separate semantic reviewer and permits one bounded repair/review. Three versioned augmentation prompts in `core/prompts/` are hash-checked. No model HTML executes.

`app/slides/store.py` stores account-private overlays in `lecture_augmentations` in existing SQLite: stable original source/anchor IDs, before/after position, addition IDs/content, pending preview, optimistic version and 20-step undo/redo. It never writes teaching tables or source files. Source changes preserve but hide/lock old overlays.

`app/courses.render_lecture` composes saved additions with unchanged original section markup before the existing reader controllers initialize. The `routePages` map in the page's study context keeps study events, teacher notes and the practice panel's evidence links tied to original pages. Stable `#slide=<id>` links preserve identity across insertion; legacy numeric hashes still identify original pages.

`app/server/generation.py` exposes authenticated augmentation state/actions/one-slide preview, reusing the existing model configuration, quotas and transport. `app/web/assets/augmentation.js` and `.css` provide contextual prompts, preview confirmation and editing inside the lecture viewer. See [the feature guide](app/slide-generation.md).
