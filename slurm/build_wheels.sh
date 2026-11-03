#!/bin/bash
# Run once on a login node (internet available) to stage wheels the Alliance wheelhouse lacks.
# PyMuPDF only ships a cp310 wheel in the wheelhouse; we stage a cp312 wheel from PyPI.
set -euo pipefail
module purge
module load StdEnv/2023 python/3.12
WHEELS="${WHEELS:-${SCRATCH:-$HOME/scratch}/wheels}"
mkdir -p "$WHEELS"
python -m pip download --dest "$WHEELS" --only-binary=:all: "PyMuPDF>=1.26,<2"
echo "Staged wheels in $WHEELS:"; ls -1 "$WHEELS"
