#!/bin/bash
# SlideMate environment on Alliance clusters (Nibi). Source this file; never put module loads in ~/.bashrc.
#
#   Login node, development:      VENV_DIR=.venv source slurm/setup_env.sh
#   Inside a Slurm job:           source slurm/setup_env.sh          # venv in $SLURM_TMPDIR
#   WITH_VLLM=1                   also install vLLM from the Alliance wheelhouse (GPU jobs)
#   WITH_NODE=1                   also load Node.js 22 (browser/unit tests only)
#   WHEELS=$SCRATCH/wheels        extra wheels prepared by slurm/build_wheels.sh (PyMuPDF for cp312)
#
# Everything installs with --no-index from the Alliance wheelhouse plus $WHEELS.
module purge
module load StdEnv/2023 python/3.12
if [ -n "${WITH_NODE:-}" ]; then module load nodejs/22.23.4; fi

VENV_DIR="${VENV_DIR:-${SLURM_TMPDIR:-/tmp}/slidemate-venv}"
WHEELS="${WHEELS:-${SCRATCH:-$HOME/scratch}/wheels}"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ ! -x "$VENV_DIR/bin/python" ]; then
  virtualenv --no-download "$VENV_DIR"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
# The editable install is slow on networked filesystems, so skip it when the package already imports.
if [ -n "${FORCE_INSTALL:-}" ] || ! python -c "import slidemate" 2>/dev/null; then
  pip install --no-index --quiet --upgrade pip
  pip install --no-index --quiet --find-links "$WHEELS" -e "$REPO_DIR[app,ingest,test]" \
    || pip install --no-index --quiet --find-links "$WHEELS" -e "$REPO_DIR"
fi
if [ -n "${WITH_VLLM:-}" ]; then pip install --no-index --quiet vllm; fi

export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-1}"
export SLIDEMATE_RESULTS="${SLIDEMATE_RESULTS:-${SCRATCH:-$HOME/scratch}/slidemate-results}"
export SLIDEMATE_CACHE="${SLIDEMATE_CACHE:-${SCRATCH:-$HOME/scratch}/slidemate-cache}"
