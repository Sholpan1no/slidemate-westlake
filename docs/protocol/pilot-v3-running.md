# Running and reviewing the v3 ten-slot pilot

This is a development pilot, not the larger comparison. No new live model calls were made during implementation. The previous pilots and prompts remain unchanged. Use the new runner and config; the older runner remains available for historical setup reference.

From Terminal, with `SLIDEMATE_API_KEY` already exported, run this single line:

```sh
cd ~/Documents/slidemate-westlake && python tools/pilot_slidemate_ten_v3.py --output artifacts/pilot-slidemate-ten-v3-01
```

Output: `artifacts/pilot-slidemate-ten-v3-01/`. An existing directory is rejected, including a failed or interrupted run. Do not delete it to retry; use a fresh suffix. Offline validation needs no key: `python tools/pilot_slidemate_ten_v3.py --preflight`.

Report completion by sending the final JSON summary and output path. On error, send the terminal traceback and `manifest.json` status/error. Keep the entire run directory, including partial outputs. Do not send credentials. The private call/request files contain lecture text and model responses; they are local audit evidence.

`complete` means execution ended and all ten outcomes were retained; it does not mean ten accepted or independently valid questions. Inspect counts of `ok`, `flagged`, `invalid`, and `error`. If Curator fails before allocation, there are no invented question outcomes: the failed manifest and raw attempts document the failure before slots existed. If interrupted after allocation, allocation, completed-unit `items.partial.json` / `stages.partial.json` snapshots, and the append-only request/response ledgers preserve planned slots and partial work; do not silently classify unfinished slots as accepted.

The manifest records the exact configuration, DeepSeek deployment alias (`deepseek-flash`), provider endpoint/options, temperature 0, top_p 1, no seed, prompt hashes, code hashes, source and inventory hashes. Each returned model identity is recorded in `calls.private.jsonl`; an API alias may not identify immutable backend weights. Snapshots of config, deck, inventory and prompt text accompany the manifest. `requests.private.jsonl` records every request before dispatch and pairs with the response ledger by request fingerprint and call order. `items.json` includes initial drafts, critic verdicts, revisions and per-slot failures. `allocation.json` records the pages and bounded text actually supplied, their hashes, context rationale, any truncation, and frozen kinds/Bloom offsets.

# Reproducibility check

Retain the first structurally completed v3 run as the fixed-input reference, including poor questions and failed slots; do not choose it for favorable quality. Make at least two further independent executions after the first run, without changing source, code, prompts, config, goals, contexts or slots:

```sh
python tools/pilot_slidemate_ten_v3.py --repeat-from artifacts/pilot-slidemate-ten-v3-01 --output artifacts/pilot-slidemate-ten-v3-repeat-02
python tools/pilot_slidemate_ten_v3.py --repeat-from artifacts/pilot-slidemate-ten-v3-01 --output artifacts/pilot-slidemate-ten-v3-repeat-03
python tools/compare_pilot_repeats.py artifacts/pilot-slidemate-ten-v3-01 artifacts/pilot-slidemate-ten-v3-repeat-02 artifacts/pilot-slidemate-ten-v3-repeat-03
```

Repeat mode verifies hashes and recomputed allocation before any API calls, reuses the catalog (no new Curator selection), and makes fresh Questioner/Critic calls without a response cache. Thus it isolates downstream generation/revision variation given a fixed catalog, not end-to-end Curator stability. A later separate end-to-end repeat study should label catalog/goal/context variation explicitly. Temperature 0 reduces sampling variation but does not guarantee deterministic output. Review observed model identity for backend changes before interpreting variation.

Compare every matching slot's question, answer, rubric, misconceptions, source dependence, actual reasoning and Bloom demand. The comparison utility reports exact content differences, outcomes and revision counts; it does not treat lexical differences as semantic or quality differences. Have reviewers independently judge whether variants assess equivalent goals, and record evidence-backed criterion changes and their reasons. Preserve every repeat, failure and disagreement. Three runs are a diagnostic reproducibility check, not a statistical claim of robustness.

# Independent quality and baseline gate

Complete each run's `review-template.json` using the table criteria Sup., Con., Corr., Ans., Clar., Goal, Bloom and Diag., with an additional explicit own-words reasoning check. Keep nulls until reviewed; use qualitative findings and source citations, not invented formal scores. Judge Cov. and NonRed. over the complete ten-slot set, including failures. Use `coverage.json` and independently review the source-based lecture inventory; page contact and full catalog allocation do not establish substantive lecture coverage.

Compare all ten new outcomes against all ten v2 outcomes and manual-02 as context. Catalogs and slots can differ across historical runs, so match goals/pages explicitly and document unmatched topics rather than implying question numbers are paired equivalents. Consult `pilot-v3-review.md` for the historical qualitative review. Critic flags, passes and rounds remain separate from independent judgments; reviewer agreement or adjudication should be recorded.

Do not proceed to the larger baseline comparison until the new pilot and fixed-input repetitions have been evaluated, especially v2 regressions 2/3/4/6/8 and American Revolution coverage. Freeze the resulting protocol before baseline generation. Maintain the same lecture text/image availability, budget, language, eligible model/parameter conditions, goal/context access rules, retry/revision accounting and independent review criteria across comparison conditions; disclose any intentional method-specific differences. Do not give only SlideMate hidden supporting pages or select favorable outputs from repeats. Prompt changes and passing offline tests establish implementation behavior, not improved quality scores or baseline superiority.

# Implementation validation (2026-11-26)

- Final full Python suite: **503 passed, 2 skipped, 45 subtests passed**. Five existing PyMuPDF/SWIG deprecation warnings remain.
- The host lacked the optional declared app dependency `argon2-cffi`; it was installed into `/tmp/slidemate-v3-test-deps` for validation, without changing the global environment. Full-suite command: `env -u SLIDEMATE_API_KEY PYTHONPATH=src:/tmp/slidemate-v3-test-deps python -m slidemate test --suite python`.
- Offline v3 preflight passed for all 38 lecture pages, ten slots and DeepSeek at temperature 0. The runner integration tests use a scripted provider, including transport failures and fixed-input repeats; no live pilot was launched.
- Verified all 123 pre-existing artifact/prompt files against a start-of-task SHA-256 snapshot: unchanged. `git diff --check` passed.
- Regression tests establish payload delivery, citation bounds, explicit failure rejection, failed/flagged slot retention, revision histories, goal/context replay integrity and coverage traceability. Prompt contract tests do not establish that the model will follow semantic instructions; new-pilot and independent repeat evaluation remain required.
