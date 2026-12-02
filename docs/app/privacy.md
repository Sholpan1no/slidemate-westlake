# Data handling and security boundaries

This is a local/internal research prototype, not a production identity platform. Localhost is the default; public exposure requires a separate design. No credentials, account databases, student data or private lectures belong in Git or issues. Ignore rules do not authorize force-adding them.

## Distinct storage paths

**Workspace accounts:** Argon2id password hashes, hashed session tokens and persistent login failure counters live in private SQLite. Cookies are HttpOnly / SameSite=Strict, with a 12-hour absolute session lifetime and Secure when configured for HTTPS. Roles and course ownership are checked server-side; classroom credentials and university connections are independent.

**Course activity:** authenticated student slide opens and accepted course AI questions are logged to `study_events`. Questions are stored before inference; successful answers are persisted, failures leave an empty answer. Owners can inspect course activity. The database contains account IDs even when `TEACHING_ANONYMIZED=1` hides them in teacher API responses. No automatic retention deadline exists. This separate log is not controlled by reviewed-bank sharing/research consent. Do not deploy for real participants until this behavior is covered by participant information and the applicable retention/consent design.

**Lecture uploads:** originals, rendered images and replacement versions live in private `lecture-files/`, with metadata/notes in SQLite. Draft/Hidden access requires the owning teacher. Published-resource routes follow existing policy, including some directly accessible published lecture pages. Never infer confidentiality merely from a login-protected catalog. Back up the database and file directory together.

**Browser records:** annotations, highlights, selected archives, progress, local discussions and opt-in visual practice text use browser storage. They are origin-scoped, not isolated by account and not synchronized across devices. Sign-out does not erase them. Browser annotations do not change the original uploaded file. A shared browser profile can reveal these records. Clearing time history does not delete source highlights/notes.

**Reviewed-bank records:** private practice sessions remain in process memory; optional local history, teacher summaries and research metadata have separate explicit controls. The offline dataset validator checks declarations of consent, de-identification and approval/exemption; it does not verify those declarations or scrub identifying data. Public data release needs separate permission.

**Visual practice:** a user explicitly starts a request sending frozen slide pixels/text and later dialogue to the operator provider. Sessions retain snapshots, private rubrics and dialogue in bounded process memory (30-minute expiry). Browser text saving is opt-in, capped at 100 records, excluding image pixels, private rubrics and full answers. University mode refuses this feature.

**Optional legacy university tokens:** sent only through same-origin POST and the fixed campus endpoint, held in server memory behind random sessions. Default lifetime two hours; disconnect, workspace logout, expiry or restart invalidates them. Tokens are not returned to the browser or stored in localStorage, SQLite, archives, logs or config. The adapter redacts credential echoes and bounds responses. Remote plain HTTP token entry is rejected; campus connectivity is needed on the server.

The default shared server key is stored only in the private administrator configuration/environment, outside the repository and web root. Students never enter it, and status endpoints/browser assets omit it. Model routes served by the application require sign-in and apply request limits.

Operator Responses requests use `store: false`; campus Chat Completions has its own request format. Neither proves provider-wide non-retention. Do not make a blanket zero-storage claim. Already submitted upstream requests can continue until timeout after local cancellation.

## AI lecture additions

Account-private `lecture_augmentations` rows live in the existing account database, separately from course activity. They store source revision hashes, generated content and supporting quotes, original source/anchor IDs, placement, instructions/objectives, model/review metadata, one pending preview and 20-step undo/redo. No new original-file copies are created; source text/notes are resolved from the authorized lecture when generating. Legacy `slide_projects` rows are retained; they have no automatic migration or expiry.

Explicit source-transfer consent sends full original lecture text/notes, selected/nearby pages, objectives, instructions and the previous addition for regeneration to the existing configured provider. University mode never falls back to operator credentials. A different account cannot see the overlay; teachers do not automatically receive student additions. Generated-slide reads/questions are excluded from original-page analytics to avoid misattribution. Original-page activity retains its existing policy.

There is no automatic expiry. Delete removes an active addition, but persisted undo/redo may still retain it; this is reversible removal, not guaranteed erasure from the database/backups. Include these rows and legacy rows in account-level retention/deletion procedures. No export or database-purge UI is introduced. See [workflow and limits](slide-generation.md).

## Operational limits

Host/network/origin checks, bounded bodies, sessions, response sizes and concurrency limits remain in place. Process-local limits are not shared across workers and are not billing caps. The standard-library server, converters and renderers are not a hardened public upload service. Do not expose it by changing HOST alone. Tests use synthetic data and mocked providers; they are not a penetration test or a guarantee against answer leakage.
