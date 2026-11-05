# Contributing

Use Python 3.10+ and Node 22+ for tests. Install with `python -m pip install -e .`, `npm ci`, `npx playwright install chromium`. Run the commands in README.md before a PR. CI runs isolated unit, student, teacher/reader and standalone browser checks without provider credentials.

Keep HTTP/access control, domain state, model transport, prompts and presentation separate. Prefer a small function or existing generation callback over speculative infrastructure. Validate user and model inputs at boundaries. Preserve existing content and brand assets. Do not introduce a license or imply institutional authorization without the owner's direction.

English is the primary repository language. Keep README.md and README.en.md identical, and update their Chinese translation README.zh-CN.md in the same change for functionality, API, configuration, startup or limitation changes. Their technical content must match. Update docs/user-guide.md, docs/user-guide.zh-CN.md and 使用说明.md for workflow changes, and .env.example for settings. Prompt edits require version/hash updates and tests. Explain research deviations in docs/research.md; never fill missing paper results with synthetic measurements.

Use synthetic/generated fixtures. Never include credentials, private PDFs, student responses, browser exports, databases or machine-specific paths. A security report should describe a reproducible synthetic case privately to the repository owner; no secrets in public issues. License and redistribution permission remain the owner's decision.
