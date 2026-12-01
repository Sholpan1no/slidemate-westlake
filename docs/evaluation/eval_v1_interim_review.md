# Evaluation v1 interim review (2026-12-01)

This is an interim review of the local full-run artifacts in `results/eval_v1/full/`. The result is **not final** under the evaluation protocol: every system has `complete=false` because 19 judge forms remain unresolved. The `results/` directory is ignored by Git, so this document records the derived findings without publishing source questions, lecture text, or raw judge responses.

## Run and integrity

- Prepared input: 8,320 slots across 20 lectures and four systems. Of these, 57 slots were excluded before judging (51 SlideMate and 6 NotebookLM); 8,263 questions were submitted to the judge.
- Latest form per question: 8,244 `ok` and 19 `judge_failed` (99.77% valid forms). The append-only form log contains 8,323 records, including retries.
- First pass: 8,234 `ok`, 29 `judge_failed`. One resume pass yielded 8,244 `ok`, 19 `judge_failed`. No further retries had been made when this report was written.
- Remaining `judge_failed`: Plain LLM 3 (invalid forms); Bloom-CoT 8 (6 truncated, 2 invalid); NotebookLM 4 (2 truncated, 2 invalid); SlideMate 4 (2 truncated, 2 invalid). The six remaining Bloom-CoT truncations are all from lecture `epfl-cs433-f26-lec08a`.
- Judge: the campus gateway's `Qwen` alias with thinking disabled, temperature 0, seed 1, and `max_tokens=8000`. The gateway does not provide a fixed model version ID. The run used three workers after HTTP 429 errors with eight workers; request content and scoring configuration stayed the same.
- The current configuration, prepared items, prepared lectures, prompt, and rubric SHA256 values match `manifest.judge.json`. The prompt and rubric remained at their v1 hashes.
- The preceding Qwen pilot produced valid forms for all 80 sampled questions and caught the targeted defect in 14 of 15 synthetic canaries. It missed one unrelated-tasks canary.
- Synthetic evaluation tests: `PYTHONPATH=src python -m pytest tests/evaluation -q -p no:cacheprovider` returned `150 passed in 0.79s`.

## Interim system means

Each mean weights the 20 scored lectures equally. Quality metrics use scored questions only; excluded and `judge_failed` slots are not in the denominators.

| Metric | SlideMate | Plain LLM | Bloom-CoT | NotebookLM |
| --- | ---: | ---: | ---: | ---: |
| Lecture support (%) | 81.92 | 85.56 | 84.49 | 79.68 |
| Lecture contradiction (%) | 0.00 | 0.05 | 0.00 | 0.00 |
| Apply or above (%) | 50.78 | 9.30 | 63.51 | 18.05 |
| Correctness (0–2) | 1.92 | 1.96 | 1.96 | 1.86 |
| Answerability (0–2) | 1.83 | 1.83 | 1.80 | 1.50 |
| Clarity (0–2) | 1.95 | 1.98 | 1.98 | 1.94 |
| Diagnosticity | 1.77 | −0.18 | 1.20 | 0.62 |

Scored questions: SlideMate 2,025; Plain LLM 2,077; Bloom-CoT 2,072; NotebookLM 2,070. All four systems have `n_lectures_present=20` and `n_lectures_scored=20`.

## Paired comparisons

Comparisons pair all 20 lectures and apply Holm correction across the seven metrics within each baseline comparison. The following differences have corrected `p < 0.05` in the current, incomplete result:

- SlideMate diagnosticity exceeds Plain LLM, Bloom-CoT, and NotebookLM on all 20 lecture pairs (`p_holm < 0.001` in each comparison).
- SlideMate's Apply-or-above share exceeds Plain LLM by 41.48 percentage points and NotebookLM by 32.73 points (`p_holm < 0.001` in each comparison). It is 12.73 points below Bloom-CoT (`p_holm = 0.0117`).
- Against NotebookLM, SlideMate has higher answerability (`p_holm = 0.0031`) and correctness (`p_holm = 0.0346`).

The other corrected comparisons do not meet `p < 0.05`. In particular, the observed support and clarity differences against Plain LLM and Bloom-CoT should not be described as established advantages. SlideMate's observed clarity is slightly lower against both; the corrected values are `p_holm = 0.0674` and `0.0539`, respectively.

## Publication status and limitations

The frozen protocol requires `complete=true` for a final table. Retry the 19 unresolved items with the same locked configuration, retain first-pass and retry failure counts by system, and recompute score and aggregate after the judge is complete. If failures remain, describe the table as incomplete and assess their effect explicitly rather than silently dropping them.

The judge pilot tests recognition of selected synthetic defects, but it does not establish agreement with human ratings of ordinary questions. The `Qwen` gateway alias also limits exact model reproducibility. Report SlideMate's 51 excluded slots separately: the quality means characterize questions actually produced, not generation completeness. These results support a specific diagnosticity advantage and mixed findings across the other criteria; they do not support a claim that SlideMate is better on every criterion.
