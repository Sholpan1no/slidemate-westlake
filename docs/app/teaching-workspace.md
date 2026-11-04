# Teaching workspace

See the current [user guide](user-guide.md), [architecture](architecture.md), [API](api.md), [configuration](configuration.md) and [data policy](privacy.md). Teacher course ownership is separate from standalone classroom login. Course tabs labelled Coming soon have no implementation behind them.

`python -m slidemate.app.auth --db /absolute/private/accounts.sqlite3 --password-file /absolute/private/seed.json` creates demo accounts idempotently. `python -m slidemate.app.teaching --db /absolute/private/accounts.sqlite3 --web /absolute/checkout/src/slidemate/app/web --seed-demo` assigns example courses to the seeded teacher. Add `--mock-events` only to seed fictional activity. Use the same database at startup. `slidemate demo workspace` performs these steps with generated credentials and safe defaults.

Uploads are synchronous, 40 MiB by default, maximum 200 pages. PDF processing uses PyMuPDF; PPTX additionally needs LibreOffice. No OCR or editable PowerPoint reconstruction. New/replacement lectures start Draft. Due scheduled publications are evaluated on requests. Questions and successful AI answers persist for course owners, with no automatic expiry; default API anonymization does not de-identify storage. Replacement snapshots are private; delete removes unshared versions as covered by tests. Back up database and lecture-files together.
