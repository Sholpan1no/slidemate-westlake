# Experiments

Experiments are JSON configs under [`configs/`](configs/README.md), run with `slidemate run --config experiments/configs/<name>.json`
(or `slidemate eval <name>`). Results go to `$SLIDEMATE_RESULTS/<name>/<run id>/` (default `results/`, git-ignored).
Legacy simulated-student utilities are excluded from the paper; their personas live in [`personas/`](personas/). The paper pipelines, conditions, outputs and judge guards (excluding legacy simulation) are described in
[`docs/experiments.md`](../docs/experiments.md); the data formats (lecture directories, `instructor.json`, `bank.json`,
`annotations.jsonl`, `assessment.jsonl`, archives) in [`docs/data.md`](../docs/data.md).

Paper preference uses the separate [frozen v3 runner](../docs/protocol/reproduction.md); legacy judge/calibration configs are not its reproduction path.
