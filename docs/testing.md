# Verification

`slidemate test` defaults to `--suite unit`, which needs Node 22 for the Node checks; use `--suite python` without Node. `slidemate test --suite python` runs every Python suite under pytest (falling back to unittest) with credentials scrubbed and temporary state: `tests/core` (agents, pipelines, gates, prompts, ingest, package boundaries), `tests/llm` (providers with injected openers, retry, cache, recorder, factory), `tests/experiments` (config, dataset, evaluation set, simulation, baselines, judge, metrics, statistics, report) and `tests/app` (the classroom product). `--suite unit` adds the Node checks under `tests/browser`; `--suite browser` starts an isolated server and runs the Playwright checks of the app. No test calls a model.

Node checks (`--suite unit`): the three legacy `node:test` files under `tests/browser` plus `tests/frontend/*.test.mjs`. Browser checks: `npm run test:student`, `npm run test:workflows`, `npm run test:practice` and `slidemate test --suite browser` (Playwright, Chromium).

Additional checks: `slidemate prompts --verify` (prompt hashes), `slidemate eval assessment_agreement --smoke` (synthetic agreement fixture), `slidemate run --config experiments/configs/ci_mock.json --no-cache` (end-to-end authoring with a scripted provider), `python tools/check_release.py` (tracked-file and wheel boundaries).


Run commands from an editable checkout after `python -m pip install -e .`. Frontend tests use `npm ci` and `npx playwright install chromium` (Node 22+). In Linux CI, use `npx playwright install --with-deps chromium`. Optional local Chrome is selected with `PLAYWRIGHT_CHROMIUM_CHANNEL=chrome`; `CHROME_PATH` overrides the portable-presentation executable only.

```sh
python -m pip check
python -m compileall -q src tests
slidemate test --suite unit
PYTHON=.venv/bin/python npm run test:student
PYTHON=.venv/bin/python npm run test:workflows
slidemate test --suite browser
slidemate eval assessment_agreement --smoke
slidemate prompts
python -m pip wheel --no-deps . -w dist
python tools/check_release.py
```

On Windows, use the activated environment and set PYTHON using PowerShell if needed; the POSIX inline environment assignments above are shell examples, not application requirements. The workspace bootstrap's default paths use the current user's home, not a baked-in machine path.

## Scope

- Python tests cover request validation, image bounds, provider mock formats/errors, campus-session isolation, redaction, ownership, persistent lockout, expiry/CSRF, reviewed question publication, hints/explanation gates, Socratic revision/critic/source checks, quizzes, upload/rendering, deletion/replacement, publication/scheduling, question events, dataset declarations and agreement/prompt hashes. The new bootstrap test verifies generated private credentials, no inherited operator key, university mode and restart idempotence.
- Node checks cover ZIP serialization/quota failure, localization, eigenvector geometry and hash functions. They do not invoke providers.
- `test:student` starts a disposable real server and verifies empty credentials, uniform errors, show/hide password, real sessions/login/logout, four courses, search/filter/dialogs, no external requests/page errors and overflow at 1440/768/390/360px.
- `test:workflows` shares the disposable server fixture, generates a two-page PDF, uploads it via the teacher UI, checks Draft isolation, publishes, verifies persisted notes and per-slide drafts, reads it on a 390px student page, compares downloaded PDF bytes, switches language and verifies unpublication. Screenshots are generated under ignored `results/browser/`; no private lecture is needed.
- `--suite browser` checks portable/served presentation windows and printing, missing-asset recovery, public-file boundaries, mouse/touch region capture, bilingual region Q&A, highlighting, personal explanatory slides (math, citation, safe export, failure draft retention), and reviewed classroom supplements. AI outputs are mocked or the built-in explicitly fictional sample flow.
- Research smoke computes aggregate metrics from four synthetic fixture rows. It is a plumbing check, never a research result. Prompt hashes fingerprint exact versioned resources.
- Release checks inspect tracked files, catalog counts, required assets and wheel resources, and reject private/generated files, obvious credential patterns and machine-specific paths. This is a bounded automated check, not proof that arbitrary secrets or copyright issues are absent.

Private-PDF-specific historical browser scripts were not imported. Generic PDF behavior is covered using generated fixtures; no external lecture rights or private machine assets are required. Optional source-PDF unit cases and the WASI execution probe are skipped when their fixtures/toolchain are absent. No claim is made that these optional cases passed.

## Release-session evidence (2026-11-03)

Python 3.14 on macOS arm64: about 370 Python tests (as of 2026-11-04) completed, 4 optional skips, no failures; 10 Node checks passed. Student layouts and the generated-PDF teacher/student workflow passed using installed Chrome. Syntax and installed dependency checks passed. The wheel installed into a fresh virtual environment and served the login HTML and JS from outside the checkout; no source checkout is needed for serving. Requirements constraints record the tested environment, not a universal lock. The complete standalone browser suite passed, including portable/served presentation, region capture, highlights, personal slides and teacher-reviewed supplements. Python 3.12 installation and the same about 370 Python tests (as of 2026-11-04) (4 skips) plus 10 Node checks also passed; CI exercises 3.10/3.12/3.14.

The screenshot-selection test exposed a real race: closing the assistant schedules a synthetic resize event, immediately cancelling selection. Region selection now checks actual viewport dimensions; desktop/touch capture passed after the fix. Teacher reader loading/slide switching also preserves per-slide unsaved note drafts; the generated workflow verifies saved SQLite contents and draft restoration. Inherited browser assertions were updated to target the visible page language control and the classroom password form rather than hidden/ambiguous controls.

No paid or real provider requests were made. Campus text inference, model visual accuracy, quality of tutoring/assessment, answer leakage resistance, educational efficacy, human studies, physical phones, screen readers, real PPTX/LibreOffice fidelity and optional WASI execution were not validated. Public hosting was not performed. GitHub CI results are separate from these local observations.

The first GitHub run passed its Linux browser job but exposed a response-finalization race in campus model switching: a completed response was observable before its active-request slot was cleared. Cleanup now occurs before JSON is sent and is idempotent on finalization/disconnect. Immediate-follow-up/failed-switch tests cover the boundary.

## English documentation update (2026-11-05)

The primary GitHub and package overview is now English `README.md`; `README.en.md` is an identical compatibility copy, and `README.zh-CN.md` retains the Chinese translation. User guides are split by language. The overview follows the manuscript's motivation, learning principles, and two-phase agent design while keeping current implementation and research gaps explicit. Application code, prompts, credentials, provider settings, and supplied lecture/brand assets were not changed.

Validation: Markdown file/anchor links, fenced examples, English-copy equality, matching inline technical examples across translations, a bounded credential/machine-path scan of changed documentation, Python syntax, and `git diff --check` passed. The existing unit suite completed 117 Python tests with 4 optional skips and 10 passing Node checks. Wheel metadata matches the English primary README; the source archive includes both language guides and all README variants. Required web/prompt assets remain present, with private PDFs, databases, and local catalog overrides excluded from the inspected archives.

The checkout virtual environment lacks the optional setuptools build backend for a non-isolated build; packaging was verified with the bundled runtime's installed backend instead. Browser interaction suites and live providers were not rerun for this documentation/metadata-only change. No learning-effectiveness or campus-token validation was performed. Internal deployment remains pending: SSH and HTTP verification both timed out, so no remote files, private settings, or services were changed.

## In-context augmentation verification (2026-11-05)

The standalone studio acceptance record is superseded by the current in-viewer implementation. Run `python run.py test --suite unit`, `npm run test:augmentation` and the existing browser workflows. Augmentation tests use isolated accounts/SQLite, the existing seven-slide Linear Algebra lecture and a generated two-page PDF. Only provider transport is mocked; HTTP routes, authentication, persistence and browser controls are real. No live provider requests are made. Final run results are recorded below after verification.

Live inference quality/compatibility, mathematical correctness across arbitrary uploads, educational benefit, OCR, physical-device performance and screen-reader behavior are not established by fixture tests. All work remains local; commits, pushes and deployments are deferred.

Final local results: **134 Python tests run, 4 optional skips, no failures; 10 Node checks passed**. The 17 augmentation domain/HTTP checks cover exactly-one output, full source/neighbor/objective context, quote/schema rejection, review/repair, explicit confirmation, byte-identical original section markup, persistence/regeneration/reordering/deletion/undo/redo, source-revision conflicts, account isolation, authorization/origin checks, operator transport, no university fallback and slot cleanup on provider failure.

The complete Chrome augmentation acceptance passed directly in the final checkout: select original 6 of the bundled Vectors lecture, generate one preview, confirm insertion between originals 6/7, compare all original IDs and rendered bodies, edit/save/reopen, reject provider failure and two-slide output, regenerate/confirm, move/undo/redo, preserve original deep links, use presenter view, render at 1440/768/390px, and delete/undo. A teacher generated a schematic from an uploaded two-page PDF inside its existing preview, confirmed insertion between both pages and reopened it with the original page markup unchanged. Tokens were absent from saved state/browser storage. Only provider transport was mocked.

Existing student tests passed at 1440/768/390/360px; the teacher upload/Draft/publication/notes/mobile-reading/exact-download/unpublication workflow passed. All six existing standalone browser scripts passed (presentation portable/served, region, highlights, personal additions and reviewed improvements). The language regression now sets a known language before checking a visible translated control. No paid/live API calls were made.

Visual validation: the detector returned no findings for the new UI. A malformed mobile capture was replaced after viewport-specific reload. A fresh full finish review returned **ship** for seven valid desktop/tablet/mobile/preview/editor/error captures, preserving the incumbent green/white typography and edit-first workflow. This verdict covers the UI, not AI educational quality.
