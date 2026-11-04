#!/bin/bash
# SlideMate experiment with a local vLLM server on one H100 (Nibi). Run from the repository root:
#   mkdir -p logs && sbatch --array=0-7%4 slurm/run_vllm.sbatch experiments/configs/authoring_full.json
# The same server answers the system, judge and student roles unless SLIDEMATE_JUDGE_BASE_URL / SLIDEMATE_STUDENT_BASE_URL
# point elsewhere (an API, or a second job running slurm/serve_model.sbatch).
# Environment (export before sbatch, or edit here): MODEL_DIR (local weights, pre-downloaded on a login node),
#   SLIDEMATE_RUN_ID (shared by every array task; default = the array job id), WHEELS, SLIDEMATE_RESULTS, SLIDEMATE_CACHE.
#SBATCH --account=def-zhouyang
#SBATCH --gpus-per-node=h100:1
#SBATCH --cpus-per-task=14
#SBATCH --mem=120G
#SBATCH --time=03:00:00
#SBATCH --job-name=slidemate-vllm
#SBATCH --output=logs/%x-%A_%a.out
#SBATCH --requeue
set -euo pipefail
CONFIG="${1:?usage: sbatch slurm/run_vllm.sbatch <config.json>}"
MODEL_DIR="${MODEL_DIR:?set MODEL_DIR to a local model directory (download on a login node; compute jobs run offline)}"
TASK="${SLURM_ARRAY_TASK_ID:-0}"
COUNT="${SLURM_ARRAY_TASK_COUNT:-1}"
PORT=$((20000 + TASK))
mkdir -p logs
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME="${HF_HOME:-$SCRATCH/hf}"
export SLIDEMATE_RESULTS="${SLIDEMATE_RESULTS:-$SCRATCH/slidemate-results}"
export SLIDEMATE_CACHE="${SLIDEMATE_CACHE:-$SCRATCH/slidemate-cache}"
export SLIDEMATE_BASE_URL="http://127.0.0.1:${PORT}/v1" SLIDEMATE_MODEL="slidemate-model"
export SLIDEMATE_JUDGE_BASE_URL="${SLIDEMATE_JUDGE_BASE_URL:-$SLIDEMATE_BASE_URL}" SLIDEMATE_JUDGE_MODEL="${SLIDEMATE_JUDGE_MODEL:-slidemate-model}"
export SLIDEMATE_STUDENT_BASE_URL="${SLIDEMATE_STUDENT_BASE_URL:-$SLIDEMATE_BASE_URL}" SLIDEMATE_STUDENT_MODEL="${SLIDEMATE_STUDENT_MODEL:-slidemate-model}"
WITH_VLLM=1 source slurm/setup_env.sh

python -m vllm.entrypoints.openai.api_server --model "$MODEL_DIR" --served-model-name slidemate-model \
  --host 127.0.0.1 --port "$PORT" --dtype auto --max-model-len "${MAX_MODEL_LEN:-16384}" \
  --limit-mm-per-prompt image="${MAX_IMAGES:-3}" --gpu-memory-utilization 0.90 > "logs/vllm-${SLURM_JOB_ID}.log" 2>&1 &
VLLM_PID=$!
trap 'kill "$VLLM_PID" 2>/dev/null || true' EXIT

# The provider health check waits (bounded, inside Python) for vLLM to come up; no sleep in this script.
slidemate run --config "$CONFIG" --provider-base-url "$SLIDEMATE_BASE_URL" --model slidemate-model \
  --wait-for-provider 900 --shard "${TASK}/${COUNT}" --run-id "${SLIDEMATE_RUN_ID:-${SLURM_ARRAY_JOB_ID:-$SLURM_JOB_ID}}"
