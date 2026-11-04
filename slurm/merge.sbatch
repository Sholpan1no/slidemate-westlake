#!/bin/bash
# Merge the shards of an array run and compute metrics. Run from the repository root (logs/ must exist):
#   sbatch --dependency=afterany:<array job id> slurm/merge.sbatch $SLIDEMATE_RESULTS/<experiment>/<run id>
#SBATCH --account=def-zhouyang
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:20:00
#SBATCH --job-name=slidemate-merge
#SBATCH --output=logs/%x-%j.out
set -euo pipefail
RUN_DIR="${1:?usage: sbatch slurm/merge.sbatch <run directory>}"
mkdir -p logs
source slurm/setup_env.sh
slidemate merge "$RUN_DIR"
slidemate report "$RUN_DIR" > "$RUN_DIR/report.md"
