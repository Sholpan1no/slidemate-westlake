#!/bin/bash
# Run once on a login node to stage wheels into $WHEELS. PyMuPDF ships as an abi3 wheel in the Alliance wheelhouse (works on 3.12);
# this script simply copies it (and anything else you add) so jobs can install with --no-index --find-links.
set -euo pipefail
module purge
module load StdEnv/2023 python/3.12
WHEELS="${WHEELS:-${SCRATCH:-$HOME/scratch}/wheels}"
mkdir -p "$WHEELS"
python -m pip download --dest "$WHEELS" --only-binary=:all: "PyMuPDF>=1.26,<2"
echo "Staged wheels in $WHEELS:"; ls -1 "$WHEELS"
