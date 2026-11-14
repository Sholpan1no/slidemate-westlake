# Running on an Alliance cluster (Nibi)

- **Environment.** `source slurm/setup_env.sh` loads `StdEnv/2023 python/3.12`, creates a virtualenv in `$SLURM_TMPDIR` (or `$VENV_DIR`), and installs the package with `--no-index` from the Alliance wheelhouse plus `$WHEELS`. On a login node use `VENV_DIR=.venv source slurm/setup_env.sh` for development; the editable install is skipped when the package already imports.
- **Wheels.** `slurm/build_wheels.sh` stages wheels the wheelhouse lacks into `$SCRATCH/wheels`. PyMuPDF ships as an `abi3` wheel and installs on Python 3.12 directly.
- **Ingest on the login node.** `slidemate ingest` is lightweight (seconds per deck). Compute jobs consume `data/lectures/<id>/deck.json` and page images and never parse PDFs.
- **Local models.** Download weights on a login node into `$SCRATCH/models/...`; jobs run with `HF_HUB_OFFLINE=1`. `slurm/run_vllm.sbatch` starts a vLLM OpenAI-compatible server on `127.0.0.1:<20000+task>` inside the job, then runs `slidemate run --wait-for-provider 900`, whose bounded health check replaces any `sleep` in the script. Request `--gpus-per-node=h100:1 --cpus-per-task=14` (Nibi allows 14 cores per GPU) under account `def-zhouyang`.
- **Hosted APIs.** Nibi compute nodes have internet access, so `slurm/run_api.sbatch` runs API-backed experiments as small CPU jobs; pass keys with `--export=ALL,SLIDEMATE_API_KEY=...`, never in the config.
- **Arrays and merging.** `sbatch --array=0-7%4 slurm/run_vllm.sbatch <config>` shards the units; every task writes `items.<i>of<n>.jsonl` and `calls.<i>of<n>.jsonl` into one run directory named after the array job. Submit `slurm/merge.sbatch <run dir>` with `--dependency=afterany:<array job>` to merge and compute metrics.
- **Checkpointing.** Units are appended as they finish; `--requeue` plus the same `--run-id` resumes. The call cache under `$SCRATCH/slidemate-cache` makes reruns cheap across jobs.
- **Filesystems.** Keep results and caches on scratch (few large JSONL files, not many small ones); copy cleaned `results/` to project when done. Never put virtualenvs in project (file-count quota).
- **Etiquette.** Do not run experiments on login nodes; use `salloc` for interactive debugging (`salloc --account=def-zhouyang --time=02:00:00 --gpus-per-node=h100:1 --cpus-per-task=14 --mem=64G`). Poll Slurm sparingly.

## Paper preference reproduction (issue #3)

Use the frozen v3 workflow in [protocol/reproduction.md](protocol/reproduction.md):

```bash
python tools/build_frozen_acceptance.py /tmp/frozen-example
python tools/frozen_preference.py freeze /tmp/frozen-example/inputs.json /tmp/frozen-example/refrozen.json
python tools/frozen_preference.py analyze /tmp/frozen-example/refrozen.json /tmp/frozen-example/reconstructed.json --records /tmp/frozen-example/orders.jsonl
python tools/frozen_preference.py human /tmp/frozen-example/refrozen.json /tmp/frozen-example/human.json --records /tmp/frozen-example/orders.jsonl --assignments /tmp/frozen-example/human-assignments.json --labels /tmp/frozen-example/human-labels.json
```

These commands use fictional snapshots and saved/mock outputs only. They validate the engineering path, not Table 1 research results. The integration test executes this freeze → records → analysis/report and fixed-output human path.

Before any formal HPC acquisition, resolve [pending: Wenjia](protocol/pending-wenjia.md) inputs/budgets/goals, qualify the real inventory/mappings/provenance, freeze actual judge identities and resource limits, and obtain separate authorization for #4. Existing authoring/baseline Slurm configs remain acquisition utilities; they do not establish comparable generation opportunity. Unknown history stays unknown.

For a reviewed real bundle, `tools/frozen_preference.py judge` accepts only an explicit fresh-context adapter and the exact frozen judge mapping. Save each pair/judge/order attempt; reconstruct with `analyze`. Do not use `judge_authoring.json`, legacy modulo pairing, `judge_calibration.json` preference labels or `slidemate report` as paper preference reproduction. Those compatibility paths retain unrelated assessment/calibration behavior. The frozen report is the JSON written by `analyze`/`human`.

Simulated students and tutoring-baseline comparisons remain outside the paper. No formal experiment, paid call or human-label collection is part of this reproduction.
