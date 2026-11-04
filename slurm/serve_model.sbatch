#!/bin/bash
# Serve one model with vLLM for other jobs (e.g. the simulated-student model on a second GPU). Run from the repository root:
#   mkdir -p logs && sbatch slurm/serve_model.sbatch
# Prints the endpoint to logs/serve-<job>.out; point SLIDEMATE_STUDENT_BASE_URL at it from the experiment job (same cluster network).
#SBATCH --account=def-zhouyang
#SBATCH --gpus-per-node=h100:1
#SBATCH --cpus-per-task=14
#SBATCH --mem=120G
#SBATCH --time=03:00:00
#SBATCH --job-name=slidemate-serve
#SBATCH --output=logs/%x-%j.out
set -euo pipefail
MODEL_DIR="${MODEL_DIR:?set MODEL_DIR to a local model directory}"
PORT="${PORT:-21000}"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME="${HF_HOME:-$SCRATCH/hf}"
WITH_VLLM=1 source slurm/setup_env.sh
echo "endpoint: http://$(hostname -f):${PORT}/v1  model: ${SERVED_NAME:-served-model}"
exec python -m vllm.entrypoints.openai.api_server --model "$MODEL_DIR" --served-model-name "${SERVED_NAME:-served-model}" \
  --host 0.0.0.0 --port "$PORT" --dtype auto --max-model-len "${MAX_MODEL_LEN:-16384}" --gpu-memory-utilization 0.90
