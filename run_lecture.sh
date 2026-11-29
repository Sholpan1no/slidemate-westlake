#!/bin/bash
# Local orchestration against the Westlake inference service; no Slurm/SSH claim.
set -euo pipefail
cd "$(dirname "$0")"
lecture="${1:?Usage: bash run_lecture.sh beijing_normal_uni}"
[[ "$lecture" == beijing_normal_uni ]] || { echo 'Only the frozen Beijing lecture is configured'; exit 2; }
python_bin=/Users/sholpanamankeldy/miniconda3/bin/python
output="artifacts/westlake-smoke-$(date +%Y%m%d-%H%M%S)"
echo "Output: $output"
"$python_bin" tools/bounded_command.py "$output.log" 1800 "$python_bin" tools/research_execution.py "$python_bin" tools/run_single_slidemate.py --corpus artifacts/beijing_normal_uni_source_slidemate/manifest.json --config experiments/configs/westlake_smoke_one_lecture.json --lecture "$lecture" --output "$output" --execute
"$python_bin" tools/check_lecture_pilot.py "$output" "$lecture"
