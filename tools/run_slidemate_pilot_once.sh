#!/bin/zsh
# One deliberately small development pilot: one frozen lecture, ten slots, one run.
set -eu
cd "${0:A:h:h}"

manifest=artifacts/plain-llm-list-20261127/manifest.json
lecture=list-01-5f80684e5b
config=experiments/configs/slidemate_pilot_once_v10.json
deck=$(python -c "import json; m=json.load(open('$manifest')); print(next(x['deck_path'] for x in m['lectures'] if x['lecture_id']=='$lecture'))")
output="runs/$(date +%Y-%m-%d_%H%M%S)_slidemate_pilot_once_v10"

if [[ "${1:-}" == "--execute" ]]; then
  python tools/research_execution.py python tools/run_authoring_pilot.py \
    --config "$config" --deck "$deck" --split dev --output "$output" --execute
else
  python tools/run_authoring_pilot.py \
    --config "$config" --deck "$deck" --split dev --output "$output"
fi

print "pilot output: $output"
