#!/bin/bash
# SlideMate experiment against a hosted OpenAI-compatible API (Nibi compute nodes have internet access). Run from the repository root:
#   mkdir -p logs && sbatch --export=ALL,SLIDEMATE_API_KEY=... --array=0-3 slurm/run_api.sbatch experiments/configs/authoring_full.json
#SBATCH --account=def-zhouyang
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=06:00:00
#SBATCH --job-name=slidemate-api
#SBATCH --output=logs/%x-%A_%a.out
#SBATCH --requeue
set -euo pipefail
CONFIG="${1:?usage: sbatch slurm/run_api.sbatch <config.json>}"
TASK="${SLURM_ARRAY_TASK_ID:-0}"
COUNT="${SLURM_ARRAY_TASK_COUNT:-1}"
mkdir -p logs
export SLIDEMATE_RESULTS="${SLIDEMATE_RESULTS:-$SCRATCH/slidemate-results}"
export SLIDEMATE_CACHE="${SLIDEMATE_CACHE:-$SCRATCH/slidemate-cache}"
source slurm/setup_env.sh
slidemate run --config "$CONFIG" --shard "${TASK}/${COUNT}" --run-id "${SLIDEMATE_RUN_ID:-${SLURM_ARRAY_JOB_ID:-$SLURM_JOB_ID}}"
