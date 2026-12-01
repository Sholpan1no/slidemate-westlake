# Matched 100-slot SlideMate ablation

## Design

We selected five distinct concept slots from each of 20 lectures with seed 1. The
selection is fixed in `docs/evaluation/ablation_100_artifacts/selection.json` (SHA256
`3520b1d1ce6082e95255debe60a3d83bfa6fa37fbb885b5da1e6d5acbdb76f0f`).
Each arm used the same concept, lecture slides, learning goal, and source
slot specification. The ablation flags altered the effective Bloom target or
question format where appropriate. The control was regenerated with the full-task v5
authoring configuration and Critic enabled. Each ablation disabled just its
named component: Critic, Bloom targeting, evidence spans, or open-response
format. The frozen v16 bank was used to select slots, not as the control: its
questions had been generated with Critic disabled.

Qwen graded the generated question, reference answer, evidence, rubric, and
misconceptions against the lecture context using the fixed
`ablation.v1.txt` prompt. We verified exact quotes in code after Unicode,
case, whitespace, and punctuation normalization. A form counts as grounded
only when the judge says it is grounded and its supporting quote and all
cited evidence quotes are found in the lecture. The grader used the existing
evaluation Qwen gateway settings with thinking disabled and an 8,000-token
response limit. All transport failures were retried; no invalid generation
was regenerated. The final quality means use valid judged items only.

## Results

| Arm | Valid / selected | Apply+ (%) | Grounded (%) | Exact quote (%) | Diagnostic mean (0–2) | Diagnostic = 2 (%) | Open ended (%) |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Full | 100 / 100 | 71.0 | 96.0 | 100.0 | 1.99 | 99.0 | 100.0 |
| −Critic | 99 / 100 | 68.7 | 97.0 | 100.0 | 1.95 | 94.9 | 100.0 |
| −Bloom | 100 / 100 | 67.0 | 96.0 | 100.0 | 1.95 | 95.0 | 100.0 |
| −Evidence | 100 / 100 | 70.0 | 91.0 | 0.0 | 1.96 | 96.0 | 100.0 |
| −Open | 100 / 100 | 64.0 | 96.0 | 100.0 | 1.70 | 70.0 | 0.0 |

The −Critic arm had one invalid generated item, excluded from its quality
means. Its paired comparison with Full uses the same 99 valid slots: Full is
2.0 percentage points higher on Apply+ and 4.0 points higher on diagnostic
value 2. Across all 100 matched slots, Full is 4 points higher on Apply+
than −Bloom, 5 points higher on groundedness than −Evidence, and 29 points
higher on diagnostic value 2 than −Open. Full is 7 points higher on Apply+
than −Open. The direct format outcomes also behave as intended: evidence
quotes disappear in −Evidence and constructed responses disappear in −Open.

The strongest quality difference is the diagnostic decline in −Open. Critic
and Bloom targeting show smaller positive differences. The 99% diagnostic
value 2 rate in Full leaves little room for this judge to distinguish stronger
diagnostic items. Removing evidence lowers groundedness by 5 points, while
removing Critic or Bloom targeting does not lower it in this cohort. These
are descriptive component comparisons, separate from the frozen v16
cross-system evaluation.

## Reproducibility

- Tracked selection and compact results: `docs/evaluation/ablation_100_artifacts/`
  (`selection.json`, `item_scores.csv`, `ablation_table.csv`, and
  `ablation_table.json`). The score CSV contains all 500 arm-slot statuses and
  the 499 valid numeric forms, without generated question text.
- Local raw generation forms and call ledgers:
  `results/ablation_100/generation/<arm>/`.
- Local raw judge forms and call ledgers: `results/ablation_100/judge/<arm>/`.
  These ignored raw artifacts are not part of the GitHub PR.
- Authoring configuration SHA256: `996e9d40d300512b9318e6063e389f92797ad641d8e8732bef57cd2fb6efdc93`.
- Grader prompt SHA256: `2d8cab7a5020b36273727619f5df387cde850ada9ae96a343311df6101cc25fe`.
- Judge configuration SHA256: `8a2b581619c063b1c13f9ffa38dafc3e21f5780d9de0148601de40304854fcfe`.
- Synthetic tests: `python -B -m pytest tests/evaluation/test_ablation_100.py -q -p no:cacheprovider` (2 passed).

The correction to short exact-quote validation reprocessed the saved raw
forms locally. It made zero model calls, and a second revalidation pass made
zero changes.
