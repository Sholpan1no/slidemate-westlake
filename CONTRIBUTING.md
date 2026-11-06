# Contributing

- Keep `slidemate.core`, `slidemate.llm` and `slidemate.experiments` free of the app, SQLite, HTTP servers and `os.environ`; `tests/core/test_boundaries.py` enforces this.
- Never edit a prompt file in place. Add a new `*.vN.txt`, register its hash in `core/prompts/manifest.json`, and say in the pull request why the behaviour should change.
- Every design choice of the paper is a flag in `core/policy.py`; add new ablations there and in `ABLATIONS`, not as code paths in the pipelines.
- Tests run without network or model calls: inject `MockProvider` or an `opener`. `slidemate test --suite python` must pass before and after your change.
- Browser code for new behaviour goes under `frontend/` as ES modules built with `npm run build`; commit the rebuilt `assets/dist/` with the change. Legacy classic scripts are converted, not extended.
- Do not commit lecture PDFs, student data, result directories, caches or credentials. `tools/check_release.py` checks the tracked files and the wheel.
- Repository documentation is in English. The classroom app's Chinese guides live in `docs/app/*.zh-CN.md`; update them when a user-facing workflow changes.
- Distinguish implemented behaviour from research claims in documentation; the manuscript's numbers are placeholders until the experiments are run.
