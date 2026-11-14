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

## Reproduce Table 1 on Nibi

All commands from the repository root with the environment sourced (`VENV_DIR=.venv source slurm/setup_env.sh` on a login node). Set once: `export MODEL_DIR=$SCRATCH/models/<system model>` (downloaded on a login node), `SLIDEMATE_RESULTS=$SCRATCH/slidemate-results`, `SLIDEMATE_CACHE=$SCRATCH/slidemate-cache`, and `mkdir -p logs`.

1. **Ingest** every lecture: `slidemate ingest data/pdfs/<id>.pdf --out data/lectures --language en|zh [--notes ...] [--transcript ... --slide-times ...]`, then write `data/lectures/<id>/instructor.json` ([data.md](data.md)).
2. **Authoring** (full system and the five authoring ablations): `sbatch --array=0-7%4 slurm/run_vllm.sbatch experiments/configs/authoring_ablation.json`; when the array finishes, `sbatch --dependency=afterany:<job> slurm/merge.sbatch $SLIDEMATE_RESULTS/authoring_ablation/<array job id>`.
3. **Baselines**: the same with `experiments/configs/baselines_authoring.json` (NotebookLM and Auto-Slides outputs must already be archived per lecture).
4. **Judge** each finished SlideMate authoring run: `export SLIDEMATE_JUDGE_INPUT=$SLIDEMATE_RESULTS/authoring_ablation/<run id>`; also set `export SLIDEMATE_PAIRWISE_INPUT=$SLIDEMATE_RESULTS/baselines_authoring/<baseline run id>` to the completed baseline run with matching lecture revisions, languages and repeats. The judge is a different model family, so point `SLIDEMATE_JUDGE_BASE_URL/MODEL/API_KEY` at an API and submit `sbatch slurm/run_api.sbatch experiments/configs/judge_authoring.json` (CPU job; compute nodes have internet). Repeat for each SlideMate run; baseline rows themselves are not pairwise targets. Before trusting the judge, run `experiments/configs/judge_sanity.json` on one run and `judge_calibration.json` on the annotated lectures.
5. **Report**: `slidemate report <run dir> > <run dir>/report.md`; `slidemate report <run a> <run b> ...` prints one table across runs.

Each `run_vllm.sbatch` task serves one vLLM instance on port `20000 + task id` and shards the units; `--wait-for-provider 900` is the only waiting mechanism. `MAX_IMAGES` (default 3) sets vLLM's `--limit-mm-per-prompt` for multimodal runs.

Simulated-student evaluation and tutoring baselines are excluded from the paper; the former `simulate_tutoring.json` config was removed. Retained simulation utilities have no paper reproduction step.

## Issue #3 frozen preference path (draft)

Paper preference uses `tools/frozen_preference.py` and the versioned
[protocol contract](protocol/contract-v1.md). Legacy `judge`/calibration paths
are retained for compatibility and are not paper preference evidence.
Freeze before labels; archive the bundle and independent order JSONL together.
See [offline reproduction](protocol/reproduction.md) and
[manuscript dependency](protocol/manuscript-sync.md). No formal run before
research review and an agreed resource cap.
