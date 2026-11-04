# Frontend

The classroom app ships two kinds of browser code.

- **Legacy pages and modules** (`src/slidemate/app/web/*.html`, `assets/*.js`, `assets/*.css`): hand-written scripts from the first release, loaded as classic `<script>` tags, communicating through globals such as `PPTDeck`, `PPTClassroom` and `PPTI18n`. They cover the reader, the presenter, thumbnails, highlights, the chat assistant, the instructor workspace and the demos.
- **Built entries** (`frontend/` → `assets/dist/`): ES modules bundled with Vite. Each page that needs new behaviour gets exactly one entry under `frontend/src/entries/`, and the Python server injects only that entry (plus its stylesheet) instead of splicing individual script tags.

## The practice panel

`frontend/src/practice/` is the student interface of the paper (Figure 2): the question next to its slide, a free-text attempt, criterion feedback, hints, and the worked explanation that unlocks under try-first. **Today it talks to the app's reviewed question bank (`/api/learning`, `app/classroom/learning.py`)**, which scores attempts per criterion and ships two instructor-reviewed hints per question; the paper's Assessor (named misconception, feedback text) and Tutor (three misconception-conditioned hints) live in `slidemate.core` and the experiment pipelines and are not yet wired into this endpoint. The panel is a small Preact application:

| File | Responsibility |
|---|---|
| `state.js` | pure view model: reducer, hint/explain/attempt gates for the deployment's study condition (`full`, `no_try_first`, `no_feedback`, `answer_first`), labels in both languages |
| `api.js` | the `/api/learning` client (`catalogue`, `start`, `attempt`, `hint`, `explain`, `forget`) |
| `Panel.jsx` | components: catalogue of reviewed concepts, session view, feedback, hints, explanation |
| `mount.js` | launcher button and side panel; reads the page's `PPTClassroom` headers and navigates slides through `PPTDeck` |
| `practice.css` | styles, following the chat panel palette |
| `../study-events.js` | per-slide study events for logged-in readers (module form of the former classic script) |

The panel does not mount in instructor previews or for teacher roles. The server enforces every gate; the panel only hides controls the condition does not offer.

`frontend/src/lib/` holds the shared layer new modules import instead of re-implementing: `api.js` (JSON POST with the server's `{error}` contract and a timeout), `i18n.js` (the active UI language), `storage.js` (safe JSON in localStorage).

## Build and test

```sh
npm ci                     # Node 22; installs Vite, Preact and Playwright
npm run build              # writes src/slidemate/app/web/assets/dist/lecture.js and lecture.css (committed)
npm run test:frontend      # node:test over the pure modules (state, api)
PYTHON=.venv/bin/python npm run test:practice   # Playwright: the panel mounts in the reader and scopes requests to the lecture
```

Dependencies (Vite, Preact, Playwright) are declared once in the root `package.json`; `frontend/package.json` only marks the directory as ES modules. The built files are committed so that `pip install` and the cluster never need Node; CI rebuilds and fails if the committed bundle is stale. Output names carry no hashes because `app/server/static.py` serves assets from an explicit allowlist.

## Adding a page entry

1. Create `frontend/src/entries/<page>.js` and import what the page needs from `src/lib` and feature folders.
2. Register it in `frontend/vite.config.js` under `rollupOptions.input`.
3. Inject `<link rel="stylesheet" href="/assets/dist/<page>.css">` and `<script type="module" src="/assets/dist/<page>.js">` once, where the page is rendered.
4. Prefer converting a legacy module to an ES module imported by the entry over adding another classic script tag.
