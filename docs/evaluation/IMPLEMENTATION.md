# Evaluation v1: implementation instructions

This file is the complete brief for the lead agent and the subagents that write the evaluation code. Follow it exactly. If something here is ambiguous or seems wrong, stop and report it to the lead. Do not resolve it yourself.

## 0. The pipeline and its invariants

```
question → fixed yes/no rubric → verified evidence → code-side score → lecture-level aggregation
```

Human validation and judge validation come later and are **out of scope now**.

Non-negotiable invariants:

1. **The judge never scores.** GLM answers 18 yes/no checks and gives one Bloom label. Every number is computed by code from those answers.
2. **The judge sees only the question and the lecture text.** It never sees a system name, an answer, a Bloom target, evidence spans, a critique, hints, flags or any other metadata.
3. **Exactly one judge model (GLM) and one form per question.** No second judge, no audit, no adjudication, no pairwise calls, no claim extraction, no concept mapping.
4. **The question is evaluated alone.** Reference answers are never sent, even when a system stored one.
5. **Deterministic and reproducible.** Fixed prompt bytes, fixed rubric, temperature 0, a fixed seed, and hashes of every input recorded. `score` and `aggregate` are pure functions of files on disk: run twice, they produce identical bytes.
6. **Failures stay visible.** Nothing is silently dropped. Every slot ends in exactly one state (Section 4.1), and the state counts appear in every table.
7. **Runs never block.** A call that cannot produce a valid form after its retries is recorded as `judge_failed`, and the run moves on. A rerun of the same command resumes.
8. **Standard library only** (Python ≥ 3.10). No new dependencies: no pydantic, PyYAML, rapidfuzz, numpy or pandas.

## 1. Scope

**Build now:** `prepare`, `judge`, `score`, `aggregate`, plus tests.

**Do not build:** human-validation tooling, judge meta-tests, figures, a UI, a web server, notebooks, coverage (C4), claim-level grounding, partial-support states, an "n.a." answer, embedding similarity, or support for multiple judges.

## 2. Repository rules

- New package: `src/slidemate/evaluation/`. New tests: `tests/evaluation/`. Config: `experiments/configs/eval_v1.json`.
- Do not modify `src/slidemate/experiments/`, `src/slidemate/core/` or `src/slidemate/llm/`. You may import from them.
- Reuse these, do not reimplement them:
  - `slidemate.llm.factory.build_provider` and `wrap_provider` (retry, cache, call ledger)
  - `slidemate.llm.base`: `Request`, `Message`, `GenerationParams`, `ProviderError`
  - `slidemate.llm.mock.MockProvider` for every test
  - `slidemate.core.ingest.read_deck` and `Slide.grounding_text()` for lecture text
  - `slidemate.experiments.stats`: `bootstrap_ci`, `wilcoxon_signed_rank`, `holm_correction`, `mean`
- Add `"slidemate.evaluation" = ["rubric.json", "prompts/*.txt"]` to `[tool.setuptools.package-data]` in `pyproject.toml`.
- `rubric.json` and `prompts/judge.v1.txt` already exist. **Do not edit them.** Changing either is a protocol change that only the user can approve. Read them through `slidemate.evaluation.rubric` (Section 3).
- No private data in tests. Use synthetic decks and questions only.
- Do not commit or push. The lead handles git.

## 3. Package layout

```
src/slidemate/evaluation/
  __init__.py
  __main__.py      # python -m slidemate.evaluation <command>
  rubric.json      # FROZEN (exists)
  prompts/judge.v1.txt   # FROZEN (exists)
  rubric.py        # loads rubric.json and the prompt; constants; sha256 of both     (lead, Task 0)
  schema.py        # dataclasses + JSONL read/write helpers                          (lead, Task 0)
  corpus.py        # lecture registry and lecture text rendering                     (Agent A)
  ingest.py        # four system adapters + slot freezing                            (Agent A)
  prepare.py       # `prepare` command                                               (Agent A)
  judge.py         # request rendering, call, parse, validate, repair, resume        (Agent B)
  verify.py        # quote verification                                              (Agent C)
  score.py         # form → ScoredItem                                               (Agent C)
  aggregate.py     # lecture table, system table, comparisons, W/T/L                 (Agent C)
  cli.py           # argparse wiring                                                 (lead)
```

`rubric.py` must expose:

- `CHECK_IDS`: the 16 check IDs, in prompt order
- `GROUNDING_IDS = ("G1", "G2")`
- `FORM_KEYS = GROUNDING_IDS + CHECK_IDS + ("BLOOM",)`
- `SEVERITY[check_id]`
- `DIMENSIONS[dim] = [check_ids]`
- `BLOOM_LEVELS`, `APPLY_PLUS`, `BLOOM_ALIASES`
- `prompt_text()`, which returns the exact file bytes decoded as UTF-8
- `prompt_sha256()`, `rubric_sha256()`

A test asserts that every key in `FORM_KEYS` appears in the prompt's OUTPUT block in the same order, and that every check ID in `rubric.json` appears in the prompt.

## 4. Data contracts (`schema.py`)

Use frozen dataclasses. On disk, each record is one JSON object per line, with UTF-8 and `ensure_ascii=False`.

### 4.1 `Item`: one slot (written by `prepare`, file `items.jsonl`)

| Field | Type | Meaning |
|---|---|---|
| `item_id` | str | `f"{system}:{lecture_id}:{slot:03d}"` |
| `system` | str | `plain_llm`, `bloom_cot`, `notebooklm` or `slidemate` (ablations later: `slidemate_no_critic`, …) |
| `lecture_id` | str | canonical ID from the lecture registry |
| `slot` | int | 0 to 103 |
| `state` | str | `ok`: sent to the judge. `failed`: the system produced no usable question (scored with the worst values). `excluded`: capture shortfall (Section 5.3); not scored, only counted |
| `question` | str | question text as shown to the student ("" unless `ok`) |
| `stimulus` | str | "" if none |
| `options` | list[str] | [] if none |
| `source` | dict | `{"path", "sha256", "line" or "index", "source_item_id"}` for traceability |
| `meta` | dict | never shown to the judge. Examples: `{"flagged": false, "is_duplicate": false}` |

An item is `failed` if the source row's status is not `ok` or its question is empty after `.strip()`.

### 4.2 `FormRecord`: one judge attempt result (written by `judge`, file `forms.jsonl`)

| Field | Type |
|---|---|
| `item_id` | str |
| `status` | `ok` or `judge_failed` |
| `form` | dict or null: the parsed, normalized form (Section 6.4) |
| `raw` | list[str]: raw response texts, at most 2 (the first call and the repair) |
| `errors` | list[str]: validation or transport errors, in order |
| `error_kind` | str or null: `transport`, `truncated` or `invalid_form` |
| `attempts` | int: judge calls made (1 or 2) |
| `model` | str or null: returned model ID |
| `request_sha` | str: `Request.fingerprint()` of the first call |
| `usage` | dict or null |
| `ts` | ISO-8601 UTC |

Append-only. When an item has several records, the latest one wins.

### 4.3 `ScoredItem` (written by `score`, file `scored.jsonl`)

`item_id`, `system`, `lecture_id`, `slot`, `state`, plus:

- `state` here is one of `ok`, `failed`, `excluded` or `judge_failed`
- `supported`: bool or null
- `contradicted`: bool or null
- `sup_unverified`: bool
- `con_unverified`: bool
- `quotes`: list of `{"check", "quote", "verified", "tier"}`
- `scores`: `{"correctness", "answerability", "clarity", "diagnostic"}`, each an int in −2…2, or null
- `composite`: int (−8…8) or null
- `bloom_level`: str or null
- `apply_plus`: bool or null
- `failed_checks`: list[str]

`excluded` and `judge_failed` rows have null metrics and enter no column.

## 5. `prepare` (Agent A)

### 5.1 Lecture registry (`corpus.py`)

- The canonical registry is `artifacts/plain-llm-list-20261127/manifest.json`. It must have 20 lectures with unique `lecture_id`. Each entry has `deck_path`, `deck_sha256` and `source_filename`.
- For each lecture: verify `sha256(deck_path) == deck_sha256`, then `read_deck`, and check that `deck.id == lecture_id`.
- `lecture_text(deck)` returns `"\n\n".join(f"[p.{s.page}]\n{s.grounding_text().strip()}" for s in deck.slides if s.grounding_text().strip())`. Pages appear in deck order. **No truncation.** If `len(text) > config.max_lecture_chars` (default 60000), stop with an error. The current maximum is about 41k.
- Write `lectures.jsonl` with `{lecture_id, deck_path, deck_sha256, revision, source_filename, pages, text_sha256, text_chars}`.

### 5.2 Adapters (`ingest.py`)

Each adapter returns a dict `{lecture_id: [candidate rows in source order]}`. A row has `question`, `stimulus`, `options`, `ok: bool`, `source` and `meta`. Each adapter verifies its source checksums before reading anything, and stops on any mismatch.

| System | Source | Mapping rules |
|---|---|---|
| `plain_llm` | `results/plain_llm_evaluation_frozen_20261128/` | Verify every line of `SHA256SUMS.txt`. Read `index.json` → `lectures[].question_file`. Each line is a row with `task.question`, `task.stimulus` and `task.options`. `ok = status == "ok" and item_status == "ok"`. Check that the row's `revision` equals the deck revision. Never read `reference_answer`. |
| `bloom_cot` | `results/bloom_cot_20x104_collection/questions_all_20x104.jsonl` | Verify its line in `SHA256SUMS.txt`. Fields used: `lecture_id`, `item_id`, `question`. **Drop `bloom` and `generation_reasoning`.** Stimulus is "" and options are []. |
| `notebooklm` | `results/notebooklm-all20-questions.jsonl` | Map `source_file` to `lecture_id` through the registry's `source_filename`. Stop if any value fails to map or if a lecture is missing. Keep duplicates. Put `is_duplicate` (`"да"` → true, `"нет"` → false) in `meta`. Use `question` only. Record the file's sha256 in `source`, since it has no checksum file. |
| `slidemate` | Config lists one run directory per lecture | Require `manifest.json` with `status == "complete"`, and read `bank.json`. Require `bank.deck_id == lecture_id` and `bank.revision == deck.revision`. Rows are `bank.tasks[]`, using `question`, `stimulus` and `options`. Never read `reference_answer`, `evidence`, `bloom`, `rubric`, `hints`, `critique`, `anticipated_misconceptions` or `math_certificate`. Put `flagged` in `meta`. Stop if two run directories map to the same lecture. Lectures without a run are simply absent; that is allowed while generation is ongoing. |

### 5.3 Slot freezing

With `N = config.slots_per_lecture` (104) and `seed = config.seed`:

- **More than N rows:** order the rows by `sha256(f"{seed}:{system}:{lecture_id}:{source_index}")`, keep the first N, then restore their source order. Record the dropped `source` refs in the prepare manifest.
- **Exactly N rows:** keep all.
- **Fewer than N rows:** the missing slots get `state = "failed"` if the system's `missing_policy` is `fail`, or `state = "excluded"` if it is `exclude`. Config sets `notebooklm: exclude` (capture loss). All other systems use `fail`.
- Assign slots 0…N−1 in source order. Rows with `ok == false` become `failed` items.
- If a lecture is absent for a system (for example, SlideMate before generation finishes), write no items for it and list it under `absent` in the manifest.

### 5.4 Outputs

`<out>/items.jsonl`, `<out>/lectures.jsonl` and `<out>/manifest.prepare.json`. The manifest contains:

- config sha256, git commit and dirty flag
- every source path with its sha256
- per system × lecture counts of `ok`, `failed`, `excluded`, dropped and absent
- `items_sha256`

`prepare` refuses to overwrite an existing `items.jsonl` unless it is byte-identical to the new one. Re-preparing after SlideMate lectures arrive goes to a **new** output directory.

## 6. `judge` (Agent B)

### 6.1 Request

- `system` = `rubric.prompt_text()`, unchanged.
- One user message. Optional parts appear only when non-empty:

```
<lecture>
{lecture_text}
</lecture>

<question>
{question}
<stimulus>
{stimulus}
</stimulus>
<options>
A. {options[0]}
B. {options[1]}
</options>
</question>
```

- `params = GenerationParams(temperature=0, top_p=1, seed=config.seed, max_tokens=config.judge.max_tokens (2000), json_mode=config.judge.json_mode)`
- `tag = "eval_judge"`

Put the lecture **before** the question so that the prefix stays identical across a lecture's items.

### 6.2 Provider

`build_provider(config.judge.provider, env=os.environ)`, wrapped with `wrap_provider(cache_dir=…, record_path=<out>/calls.jsonl, run_id=…, item_context=<ContextVar>)`. Set the ContextVar inside each worker through `contextvars.copy_context().run(...)`.

**Guard:** refuse to start if the configured model name, lowercased, contains `deepseek` or `gemini`. Those are the generator families.

### 6.3 Flow for one item

1. Send the request. A `ProviderError` after the provider's own retries gives `judge_failed`, with `error_kind` set to `truncated` if `kind == "truncated"` and `transport` otherwise. Do not repair either kind.
2. Parse: strip whitespace; if a code fence is present, take its content; take the substring from the first `{` to the last `}`; then `json.loads`.
3. Validate and normalize (Section 6.4).
4. If parsing or validation fails, make exactly **one** repair call: the messages are the original user message, then an assistant message with the raw text, then a user message `"Your previous reply was not valid: {'; '.join(errors)}. Return only the complete corrected JSON object."`, with `tag = "eval_judge_repair"`. Parse and validate again. If it still fails, the record is `judge_failed` with `error_kind = "invalid_form"`.
5. Append one `FormRecord` under a lock, and `flush` + `fsync`.

### 6.4 Validation and normalization

Collect all errors; don't stop at the first one.

- All 19 `FORM_KEYS` must be present. Extra keys are ignored and noted in `errors` without invalidating the form.
- `answer`: `str(x).strip().lower()` must be in `{"yes", "no"}`.
- `reason`: a string. It must be non-empty when the answer is `no`, and for `DIA3` when the answer is `yes`.
- `G1`: when `yes`, `quotes` must be a list of 1–3 non-empty strings. When `no`, quotes are ignored and stored as [].
- `G2`: when `no`, 1–3 non-empty quotes are required. When `yes`, quotes are ignored and stored as [].
- `BLOOM.level`: lowercased, mapped through `BLOOM_ALIASES`, and it must be in `BLOOM_LEVELS`. `operation` must be a string.
- The normalized form keeps only the fields above, in `FORM_KEYS` order.
- **Do not check quote verification here.** That belongs to `score`, and the judge is never asked to fix quotes.

### 6.5 Run control

- `judge --items <items.jsonl> --out <run_dir> --config <cfg>`, with options `--workers` (default from config: 8), `--limit K`, `--item-id` (repeatable), and `--systems`.
- Only items with `state == "ok"` are judged.
- **Resume:** load `forms.jsonl`, skip items whose latest record is `ok`, and judge the rest. `judge_failed` items are therefore retried on every rerun.
- **Version lock:** on the first run, write `manifest.judge.json` with `prompt_sha256`, `rubric_sha256`, the config sha256, `items_sha256`, `provider.describe()`, the params, the git commit and dirty flag, and the start time. A later run into the same directory must match every hash, or it refuses to start. At the end of each run, update the counts, the set of returned model IDs, the token totals and the end time.
- Ordering does not matter. Every call is stateless, so there is no need to shuffle.
- Print one line per 50 items: done, ok, judge_failed. Nothing else.

## 7. `score` (Agent C)

### 7.1 Quote verification (`verify.py`)

- `norm1(s)`: NFKC; map `‘’ʼ` to `'`, `“”` to `"` and `–—−` to `-`; casefold; collapse runs of whitespace to one space; strip.
- `norm2(s)`: `norm1(s)` with only `ch.isalnum()` characters kept.
- Before matching, strip surrounding quote characters from the quote. If it contains `...` or `…`, split on them and drop empty parts. Every part must verify.
- A part verifies at **tier 1** if `len(norm2(part)) >= 12` and `norm1(part)` is a substring of `norm1(lecture_text)`.
- A part verifies at **tier 2** if tier 1 fails, `len(norm2(part)) >= 20`, and `norm2(part)` is a substring of `norm2(lecture_text)`.
- Otherwise the quote is unverified. Quotes are checked against the lecture text only, never the question.
- Precompute both normalized lecture strings once per lecture.

### 7.2 Scoring rules (`score.py`)

For `state == "ok"` with a latest `FormRecord` of `ok`:

- `supported = G1 == "yes" and every G1 quote verifies`. `sup_unverified = G1 == "yes" and not supported`.
- `contradicted = G2 == "no" and every G2 quote verifies`. `con_unverified = G2 == "no" and not contradicted`.
- For each dimension, apply the first matching rule: any critical check `no` gives −2; else any major `no` gives −1; else two minor `no` give 0; else one minor `no` gives +1; else +2.
- `composite` = the sum of the four scores.
- `bloom_level` = `BLOOM.level`. `apply_plus` = `bloom_level in APPLY_PLUS`.
- `failed_checks` = the check IDs answered `no`, in `CHECK_IDS` order.

Other cases:

- `state == "ok"` with no `ok` form gives `state = "judge_failed"` and null metrics.
- `state == "failed"` takes the values from `rubric.failed_slot`: `supported = false`, `contradicted = true`, all four scores −2, `composite = −8`, `bloom_level = null` and `apply_plus = false`.
- `state == "excluded"` gives null metrics.

Outputs: `<run_dir>/scored.jsonl` (sorted by `item_id`) and `manifest.score.json` (input sha256s, counts by state).

## 8. `aggregate` (Agent C)

Input is `scored.jsonl`. A row is "scored" if its state is `ok` or `failed`.

**Lecture table** (`lecture_table.jsonl` and `.csv`), one row per system × lecture:

- `n_slots`, `n_ok`, `n_failed`, `n_excluded`, `n_judge_failed`, `n_scored`
- `sup` = 100 × mean(`supported`)
- `con` = 100 × mean(`contradicted`)
- `apply_plus` = 100 × mean(`apply_plus`)
- `corr`, `ans`, `clar`, `diag` = the mean of each score
- `bloom_counts` = counts per level, plus `failed`
- `n_sup_unverified`, `n_con_unverified`

All means are over scored rows.

**System table** (`system_table.jsonl` and `.csv`): one row per system. Each column is the mean of the lecture values, with every lecture weighted equally. Each column also gets `bootstrap_ci` over the lecture values (`n_boot = 10000`, `seed = config.seed`). Report `n_lectures`, and sum every count. Add `complete: bool`, which is false if any `judge_failed` row remains.

**Comparisons** (`comparisons.json`): for each baseline in `config.baselines` against `config.target` (`slidemate`), only when both have lectures. Use the lectures present in both; `n_lectures` is that count. For each of the 7 columns `sup, con, apply_plus, corr, ans, clar, diag`:

- per-lecture differences `d = target − baseline`
- `mean_diff` and `bootstrap_ci` over `d`
- `wilcoxon_signed_rank(target_values, baseline_values)`
- `k_better` = the number of lectures where the target is better. For `con` that means `d < 0`; for every other column, `d > 0`.
- `holm_correction` across the 7 p-values within this baseline. A `None` p-value stays `None` and is left out of the correction.

**W/T/L** (`wtl.json`): rubric-derived preference. Per lecture, order the target's scored rows by `sha256(f"{seed}:{lecture_id}:{system}:{item_id}")`, and do the same for the baseline. Pair them index-wise up to the shorter length. `composite` decides the pair: a higher target value is a win, equal is a tie, lower is a loss. Report the counts per lecture and in total.

`aggregate` writes a short `summary.md` containing only the system table and the comparison numbers as plain text. No figures.

## 9. Config: `experiments/configs/eval_v1.json`

```json
{
  "name": "eval_v1",
  "seed": 1,
  "slots_per_lecture": 104,
  "max_lecture_chars": 60000,
  "registry": "artifacts/plain-llm-list-20261127/manifest.json",
  "systems": {
    "plain_llm":  {"adapter": "plain_llm",  "path": "results/plain_llm_evaluation_frozen_20261128", "missing_policy": "fail"},
    "bloom_cot":  {"adapter": "bloom_cot",  "path": "results/bloom_cot_20x104_collection", "missing_policy": "fail"},
    "notebooklm": {"adapter": "notebooklm", "path": "results/notebooklm-all20-questions.jsonl", "missing_policy": "exclude"},
    "slidemate":  {"adapter": "slidemate",  "runs": [], "missing_policy": "fail"}
  },
  "target": "slidemate",
  "baselines": ["plain_llm", "bloom_cot", "notebooklm"],
  "judge": {
    "provider": {
      "kind": "openai_compat",
      "base_url": "https://hpc-api.westlake.edu.cn/v1",
      "model": "GLM_MODEL_ID_TO_CONFIRM",
      "api_key_env": "SLIDEMATE_API_KEY",
      "timeout_s": 180,
      "supports_json_mode": true,
      "extra_body": {},
      "retry": {"max_attempts": 5, "base_s": 1.0, "cap_s": 60.0, "jitter": true}
    },
    "max_tokens": 2000,
    "json_mode": true,
    "workers": 8,
    "cache_dir": "${SLIDEMATE_CACHE:-cache}"
  }
}
```

Paths are relative to the repository root. `judge` refuses to run while the model is `GLM_MODEL_ID_TO_CONFIRM`. The lead fills in the model ID, `supports_json_mode` and `extra_body` (for example, disabling thinking) after querying the endpoint's `/models`.

## 10. CLI

```
python -m slidemate.evaluation prepare   --config C --out D
python -m slidemate.evaluation judge     --config C --items D/items.jsonl --out R [--workers N] [--limit K] [--item-id ID ...] [--systems S ...]
python -m slidemate.evaluation score     --config C --items D/items.jsonl --lectures D/lectures.jsonl --forms R/forms.jsonl --out R
python -m slidemate.evaluation aggregate --config C --scored R/scored.jsonl --out R
```

Exit code is 0 on success and 2 on any contract or verification error, with one clear message. Never print a traceback for expected errors.

## 11. Required tests (`tests/evaluation/`)

All tests use synthetic data and `MockProvider`. They need no network and no private files.

- **rubric:** `FORM_KEYS` order matches the prompt's OUTPUT block; every rubric check ID is in the prompt; the sha256 values are stable.
- **prepare:** trimming 108 rows to 104 is deterministic and keeps source order; a short list under `fail` gives failed slots and under `exclude` gives excluded slots; an empty question becomes `failed`; a checksum mismatch aborts; an unmapped NotebookLM `source_file` aborts; the SlideMate adapter rejects a revision mismatch and an incomplete manifest. There is also a **leak test**: for a SlideMate task carrying a reference answer, evidence, a Bloom target and a critique, none of those strings appears in the rendered judge message.
- **judge:**
  - a valid form gives `ok` with 1 call
  - invalid JSON followed by a valid repair gives `ok` with 2 calls
  - invalid twice gives `judge_failed` / `invalid_form`
  - a truncated `ProviderError` gives `judge_failed` with no repair
  - code fences and surrounding text are parsed
  - `"Yes"` normalizes to `yes`, and `"analyse"` to `analyze`
  - a missing reason on `no` is invalid, as is a missing reason on DIA3 `yes`
  - G1 `yes` without quotes is invalid
  - resume skips `ok` items and retries `judge_failed` ones
  - the version lock refuses a changed prompt, rubric or config hash
  - the model guard rejects `deepseek-*`
- **verify:** an exact match is tier 1; a whitespace or line-break difference is tier 1; a punctuation or symbol difference passes at tier 2 only when ≥ 20 alphanumeric characters; a quote shorter than 12 alphanumeric characters is unverified; an ellipsis split requires every part; a quote found only in the question is unverified.
- **score:** the full truth table of the severity rule (critical beats major beats minors; 0, 1 and 2 minors); G1 yes with an unverified quote gives `supported = false` and `sup_unverified = true`; a failed slot gets the worst values; `judge_failed` and `excluded` give null; two runs produce byte-identical output.
- **aggregate:** a hand-computed 2-lecture × 2-system example for every column; lectures are weighted equally regardless of `n_scored`; the `k_better` sign is reversed for `con`; W/T/L pairing is deterministic; comparisons are skipped when the target is absent; `complete` is false when `judge_failed` remains.
- **end to end:** a synthetic corpus of 2 lectures × 2 systems × 3 items goes through `prepare`, then `judge` (mock), then `score`, then `aggregate`. Exit code is 0, and every file named in Sections 5–8 exists.

`python -m pytest tests/evaluation -q` must pass. The existing `tests/` must still pass.

## 12. Work split and order

| Task | Owner | Delivers | Starts after |
|---|---|---|---|
| 0 | Lead | `rubric.py`, `schema.py`, `__init__.py`, `pyproject.toml` package-data, config skeleton, rubric tests | — |
| A | Subagent | `corpus.py`, `ingest.py`, `prepare.py` + tests | Task 0 |
| B | Subagent | `judge.py` + tests | Task 0 |
| C | Subagent | `verify.py`, `score.py`, `aggregate.py` + tests | Task 0 |
| D | Lead | `cli.py`, `__main__.py`, end-to-end test, review of A/B/C against this file, full test suite | A, B, C |

Agents A, B and C work in parallel, and each touches only its own files plus its own test files. Shared types come from `schema.py` and `rubric.py`. If a subagent needs one of them changed, it asks the lead instead of editing the file.

**Acceptance for each subagent:** its tests pass; it changed no file outside its list; and it reports any place where this document was unclear, along with what it assumed.

## 13. After the code (lead; not part of the subagent tasks)

1. Run `prepare` on the real data and check that the counts are 20 × 104 for `plain_llm` and `bloom_cot`, and that `notebooklm` shows excluded slots only for Princeton (3), Chapter 7.3 (2) and Stanford (1).
2. Confirm the GLM model ID on the endpoint and fill in the config.
3. **Pilot:** `judge --limit 60` on baseline items only, spread over at least 3 lectures. The user reads the forms. Prompt or rubric changes are allowed only at this point, and only as a new version (`judge.v2.txt` / `eval-rubric.v2`), never by editing v1.
4. Freeze the prompt and rubric: their hashes are recorded in `manifest.judge.json`. Then score all baselines, and score SlideMate lectures as they arrive (a new `prepare` output → the same judge settings).
