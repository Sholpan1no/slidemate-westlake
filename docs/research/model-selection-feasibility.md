# Experimental workload and reproducibility

Supporting analysis for the [model comparison](model-selection-table.md), recorded 2026-11-15. Scenarios describe planning assumptions rather than measured inference. No endpoint or paid model call was made for this analysis.

## Workload assumptions

The scenarios retain four authoring opponents, 60 questions per system, complete matching, one language version per lecture, two fixed judges and both presentation orders. For L lectures, R repeats and Q retained questions, the number of matched pairs is `P = L * R * 4 * Q`, and base judge calls total `4P`.

The earlier ten-repeat configuration produces 48,000 judge calls across five lectures. A one-repeat feasibility proposal produces 4,800. The one-repeat proposal does not amend the experiment configs or manuscript, estimate ten-run variance, or replace the full experiment.

Token allowances are assumptions: 16,000 input tokens per judge call, 4,096 billable output tokens per judge call, 6,000 output tokens per initial drafting unit, and 12,000 output tokens per baseline generation call. Judge output includes reasoning as well as visible JSON; an 8,192-token sensitivity case tests that assumption. None of these allowances demonstrates complete payload handling or adequate valid-question yield.

The low/expected/high scenarios assume 0/1/3 revision rounds per question. Actual revisions, valid yields, schema retries and complete model outputs must be measured before executing a larger workload. Truncating evidence or omitting a presentation order would change the evaluation contract.

## Resource assumptions

The current resource ceiling is USD 50 total for generation and evaluation across five lectures. Standard uncached text-token rates are recorded by serving route in the [inputs](model-selection-cost-inputs.json), with official sources and observation dates. No batch, cache, off-peak, free-tier or institution discount is assumed.

| Configuration | Repeats | Revision rounds | Judge billable output per call | Generation + pairwise subtotal, five lectures |
| --- | ---: | ---: | ---: | ---: |
| A | 1 | 0 / 1 / 3 | 4,096 | $23.58 / $24.88 / $27.49 |
| B | 1 | 0 / 1 / 3 | 4,096 | $35.53 / $36.12 / $37.30 |
| A | 10 | 1 | 4,096 | $248.83 |
| B | 10 | 1 | 4,096 | $361.20 |
| A | 1 | 3 | 8,192 | $38.31 |
| B | 1 | 3 | 8,192 | $55.00 |

These subtotals cover authoring and pairwise judging. Matching, selection diagnostics, auxiliary scoring, external acquisitions, retries and any optional student work require explicit scopes and costs. The complete pipeline total remains `unknown` in the calculator. Institution-hosted models also need verified quotas, runtime and resource accounting.

The planning allocation reserves $30 for generation and pairwise judging, $10 for selection checks/matching/auxiliary work, $5 for external acquisition, and $5 for retries. These are ceilings rather than estimates of unresolved components or implemented runtime controls. Configuration A's three-revision scenario fits the core allocation with 4,096 output tokens; its 8,192-token case requires revisiting that allocation. Configuration B exceeds the core allocation in each displayed one-repeat case and exceeds the entire ceiling in the output sensitivity case.

If a required component or complete output cannot fit, revise the declared scope or use verified institution resources before execution. Changing the model only for difficult pairs, pooling different judge configurations, or dropping full stimuli would change the experiment. The ten-repeat paid design exceeds the current ceiling even with the revised candidate set.

## Reproduce offline

```sh
python3 scripts/calculate_model_selection.py --output docs/research/model-selection-cost-results.json
python3 scripts/calculate_model_selection.py --repeats 10
python3 scripts/calculate_model_selection.py --judge-output-tokens 8192
python3 -m unittest discover -s tests/models -p 'test_calculate_model_selection.py'
```

The saved output contains two configurations, one/five lectures and three revision scenarios. Input and calculator hashes identify the exact bytes. CLI overrides are labelled assumptions in the output and leave experiment configs unchanged.

Historical input observations are retained with their source provenance. The earlier decision-package revision is available at `c87263cdc5af2c4ae1a3e7587651d15c06db7b36`; it is not the current model recommendation.
