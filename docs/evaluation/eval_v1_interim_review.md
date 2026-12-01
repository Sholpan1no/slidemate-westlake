# Evaluation v1 preliminary review (2026-12-01)

This is a **preliminary, incomplete** analysis of the frozen v1 judge run. Every system has `complete=false`: 27 of the 8,263 judge-eligible questions lack an accepted first substantive form. The original run artifacts remain in the ignored `results/eval_v1/full/` directory. The corrected, reproducible analysis is in the ignored `results/eval_v1/v1_first_content/` directory.

## Selection and provenance

- The prepared input has 8,320 slots across the fixed 20 lectures and four systems. Fifty-seven slots were excluded before judging: 51 SlideMate generation shortfalls and six NotebookLM capture shortfalls. Thus 8,263 questions were sent to Qwen.
- The first pass yielded 8,234 valid forms and 29 failures. A resume pass produced 8,244 latest valid forms and 19 latest failures. However, eight of those latest successes followed an earlier `invalid_form` or `truncated` result, which makes the latest-success analysis selectively favorable to questions that happened to pass on retry.
- The corrected analysis selects each item's **first non-transport FormRecord**. Transport errors can be retried because no judge content was returned. Later successes after `invalid_form` or `truncated` are not selected. This gives **8,236 valid forms and 27 `judge_failed`** (99.67% valid forms). The excluded later successes are Plain LLM 1, Bloom-CoT 5, NotebookLM 2, and SlideMate 0.
- The 27 unresolved forms are Plain LLM 4, Bloom-CoT 13, NotebookLM 6, and SlideMate 4. The selected forms and source forms are hash-identified in `v1_first_content/selection.json`.
- Run `python tools/eval_pilot/reanalyze_v1.py --source-root /path/to/repository-with-frozen-decks` to reproduce the selection, score, aggregation, and sensitivity artifacts without model calls. The script does not modify the original form ledger.
- The frozen configuration, prepared items and lectures, prompt, and rubric hashes match the original judge manifest. The judge was the campus gateway's unversioned `Qwen` alias, with thinking disabled, temperature 0, seed 1, and `max_tokens=8000`. The run used three workers after HTTP 429 responses with eight; request content and scoring configuration were unchanged.

## Preliminary system means

Each mean weights the 20 scored lectures equally. Quality metrics use scored questions only; excluded and judge-failed slots are not in the denominators. These are **evaluation v1 definitions**, not the different estimands in the manuscript's existing Table 1.

| Metric | SlideMate | Plain LLM | Bloom-CoT | NotebookLM |
| --- | ---: | ---: | ---: | ---: |
| Lecture support (%) | 81.92 | 85.55 | 84.53 | 79.72 |
| Lecture contradiction (%) | 0.00 | 0.05 | 0.00 | 0.00 |
| Apply or above (%) | 50.78 | 9.30 | 63.42 | 18.01 |
| Correctness (−2 to 2) | 1.92 | 1.96 | 1.96 | 1.86 |
| Answerability (−2 to 2) | 1.83 | 1.83 | 1.80 | 1.50 |
| Clarity (−2 to 2) | 1.95 | 1.98 | 1.98 | 1.94 |
| Diagnosticity (−2 to 2) | 1.77 | −0.17 | 1.20 | 0.62 |

Scored questions: SlideMate 2,025; Plain LLM 2,076; Bloom-CoT 2,067; NotebookLM 2,068. All four systems have `n_lectures_present=20` and `n_lectures_scored=20`.

## Paired comparisons and sensitivity

Comparisons pair all 20 lectures and apply Holm correction across the seven metrics within each baseline comparison. The following differences have corrected `p < 0.05` in this incomplete result:

- SlideMate diagnosticity exceeds Plain LLM, Bloom-CoT, and NotebookLM on all 20 lecture pairs (`p_holm < 0.001` for each comparison).
- SlideMate's Apply-or-above share exceeds Plain LLM by 41.47 percentage points and NotebookLM by 32.77 points (`p_holm < 0.001` each). It is 12.64 points below Bloom-CoT (`p_holm = 0.0117`).
- Against NotebookLM, SlideMate has higher answerability (`p_holm = 0.0031`) and correctness (`p_holm = 0.0345`). Other corrected comparisons do not meet `p < 0.05`.

A conservative bound assigns every missing SlideMate form the worst allowed value and every missing baseline form the best allowed value, within the same lecture. Under this bound, SlideMate still has higher diagnosticity on **20/20 lectures against each baseline**. Its Apply-or-above advantage over Plain LLM and NotebookLM also holds on **20/20 lectures**. This bound concerns the 27 missing judge forms; the 51 excluded SlideMate generation slots remain outside the quality denominators and must be reported separately. Exact bounds are in `v1_first_content/sensitivity.json`.

## Attempted recovery and publication status

A diagnostic call showed that Qwen can loop on repeated `\\nabla` tokens while quoting the EPFL lecture's SGD formula. This is a decoding failure, not a token allowance issue. Under a separately approved, diagnostic-only probe, the 12 EPFL questions with truncation history were tested at `frequency_penalty` values 0.1, 0.2, 0.3, and 0.5. The numbers of valid forms were **6/12, 1/12, 5/12, and 0/12**, respectively. Penalties reduced looping but produced other invalid forms. None met the gate for a balanced EPFL rerun, and no penalty-based results entered the v1 analysis.

The original Qwen pilot caught 14 of 15 targeted synthetic canaries and produced 80 valid forms for sampled questions. This does not establish agreement with human ratings of ordinary questions. The gateway does not expose a versioned Qwen model ID. The frozen v1 protocol requires `complete=true` for a final table, so this report must not be labeled final or inserted into the existing manuscript Table 1, whose claim-level grounding, expert ratings, target-level Bloom alignment, and instructor-inventory coverage are different estimands.

The user chose to stop further model calls and retain this corrected preliminary v1 result. Synthetic evaluation tests: `PYTHONPATH=src python -m pytest tests/evaluation -q -p no:cacheprovider` returned **151 passed**.
