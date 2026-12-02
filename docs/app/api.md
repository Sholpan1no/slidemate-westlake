# API Contracts

All routes below are part of the inherited implementation. University and operator modes have different context and transport contracts.

- `GET /api/health`: availability, model name and configured status; no secret values.
- `POST /api/chat`: question, slide text/notes, current slide, bounded history and optional image attachments. `language` is `zh` or `en`; legacy omission defaults to Chinese. `stream: true` returns NDJSON start/delta/done/error events; otherwise returns JSON.
- `POST /api/personal-slides`: generates up to three draft explanatory slides, validates citations and omits future slides/history. University mode supplies current-page text only; standalone operator mode may include preceding context.
- `/api/classroom/*`: anonymous room membership, teacher-authenticated management, reactions and teacher-only questions. Teacher login uses an HttpOnly, SameSite cookie; membership uses classroom headers.
- `/api/classroom/improvement-*`: consented question grouping, teacher-reviewed draft supplements and downloadable approved artifacts.
- `POST /api/learning`: catalogue, start, attempt, hint, explain, forget, share, withdrawal and research actions. Private practice stays in memory. Sharing requires membership and explicit consent.
- `/api/classroom/learning-*`: teacher-only catalogue editing, extraction, publication, summaries and research export.

Requests enforce the existing Host/network/origin rules and size limits. POST bodies are JSON. Structured model output is validated before use; arbitrary model feedback prose is discarded in concept practice. `tests/app/test_server.py`, `test_learning.py` and `test_improvements.py` are executable examples of contracts and rejection paths.

The former Chinese deck URL is an alias for the configured deck. Neither `/src/`, `/data/`, `/results/`, configuration files nor Python sources are public assets.

## Visual Socratic practice
`POST /api/socratic` accepts `start`, `attempt`, `explain`, `forget`. Start takes `language` (`en`/`zh`) and `source` (`id`, `page`, `title`, `text`, `image.dataUrl`); later actions use the returned `session` and `revision`, with `answer` for attempts. Limits: same-origin and existing Host/network/request/concurrency rules, 2 MiB body, one validated image (PNG/JPEG/WebP, ≤2048 pixels and ≤1 MiB), 100 in-memory sessions, 30-minute expiry, 8 accepted attempts/session, 4,000 characters/attempt, 100 saved browser records. Start and each accepted attempt use three sequential model calls; the existing request budget counts the HTTP transaction, not those individual model calls. No extra model credentials or configuration keys are added. Configure a vision-capable provider to use the feature; the workspace bootstrap clears inherited operator credentials; separately configured standalone demos may use explicit credentials. Legacy reviewed-bank `/api/learning` remains for compatibility and teacher tools; its static hints are what the student Practice panel (frontend/src/practice) uses; the paper's staged, misconception-conditioned hints live in slidemate.core and the experiment pipelines.


Every displayed question passes a separate prompted model check; this is not a guarantee against model error or answer disclosure. No source is fetched from a remote URL. Registered PDF pixels are selected by catalog identifiers, while HTML practice uses explicitly labeled browser snapshots.


### University model switching

These personal-connection endpoints are available only in explicitly selected legacy university mode. Shared mode returns `required: false` from status, and refuses connect/model requests with HTTP 410.

`POST /api/university/model` accepts `{"model":"Qwen"}` (or configured `deepseek-flash` / `glm-flash`) with the existing HttpOnly student session and same-origin JSON requirements. No Private Token is accepted or returned by this action. The server reuses the session credential for a completed non-streaming inference probe (`max_tokens: 16`), then updates only that session's active model. Success returns connected/model/expiresAt without rotating the cookie or extending expiry. Validation failure leaves the previous model unchanged; expired/disconnected sessions cannot activate a model. Student and global request limits apply; overlapping requests are rejected.


## Workspace and teaching

`POST /api/auth/login` accepts `id` and `password`, returning a role-directed destination plus an HttpOnly session. `GET /api/auth/session` returns identity/destination; `POST /api/auth/logout` revokes the session. Login failures use one generic error. All mutations enforce same origin.

`GET /api/teacher/today`, `/api/teacher/courses`, `/api/teacher/lecture?course=...&lecture=...` require a current teacher account. POST actions `new-course`, `status`, `rename`, `reorder`, `note`, `flag`, `delete` require course ownership where applicable. Binary `/api/teacher/upload?course=...&replace=...` accepts percent-encoded `X-Filename`. New/replacement uploads are Draft. `POST /api/study/open` records authenticated student slide activity; course question logging occurs in the chat handler. Private rendered files use `/api/lecture-file/:token/:file` with publication/ownership checks. `tests/app/test_teaching.py` and `tests/app/test_workspace_auth.py` specify rejection and persistence behavior.

`GET /api/courses` returns published course summaries; `/lecture.html?course=...&lecture=...` renders the selected lecture. Course chat uses the configured shared server provider by default, requires workspace sign-in, and sends the selected lecture context. Direct published lecture pages follow the inherited resource policy and are not all login-gated. `/api/university/connect`, `/api/university/status`, `/api/university/disconnect` and `/api/university/model` handle separate student provider connections. Never send a campus password or maintainer credential.

## In-context lecture augmentation

All endpoints require a current workspace account. Teacher access requires course ownership; students require a published lecture. State belongs only to the current account. GET `/api/lecture-augmentation?course=...&lecture=...` returns original IDs/page titles, source revision, `additions`, pending `proposal`, `past`/`future` history, role, monotonic `version` and `stale`. GET `/api/lecture-augmentation/preview` with the same query returns exactly one pending slide, not a presentation. It does not insert it.

POST `/api/lecture-augmentation` accepts same-origin JSON ≤64 KiB. Every action includes `{course,lecture,version,action}`:

- `generate`: `{sourceSlideId,anchorId,position:"before"|"after",instruction,objective?,language:"en"|"zh",allowSourceTransfer:true}`. Exactly one preview is stored; additions remain unchanged. Full original text/notes, selected slide and neighbors go to the existing AI provider. Audience is derived from the account role.
- `regenerate`: `{additionId,instruction,objective?,language,allowSourceTransfer:true}`. Preserves the saved addition and its ID/placement until confirmation.
- `insert`: `{proposalId,confirmed:true}` confirms insertion/replacement; `discard` removes only the proposal.
- `edit`: `{additionId,slide}` validates a single structured slide with source evidence; marks manual changes for review. `delete`: `{additionId}` removes only that addition.
- `move`: `{additionId,anchorId,position,relativeTo?,relation:"before"|"after"}`. Optional relative ordering requires a sibling in the same anchor/position slot. Original order is immutable.
- `undo` / `redo` restore persisted addition states, clearing pending previews; history is bounded at 20 states.

Schema/evidence failures return 422 (invalid field values may return 400), missing account 403, unavailable source/addition 404, version/source conflicts 409, body/history limit 413, and provider/session/rate errors their existing status. Model transactions reuse process-local quotas and transport lifecycle. University mode requires an account-bound connection and has no operator fallback. Operator mode uses the existing server-side configuration. No automatic paid retry. Routes `/slides`, `/slides.html` and `/api/slides/*` return 410; legacy project rows are retained without migration or export. See [limits and architecture](slide-generation.md).
