#!/bin/zsh
# Dev-only readiness pilots. Never launches a 104-slot run.
set -u
cd "${0:A:h:h}"
run_stamp=$(date +%Y%m%d_%H%M%S)
for subject in history math; do
  if [[ "$subject" == history ]]; then
    deck=data/lectures/mit_21h009_atlantic_revolutions/deck.json
  else
    deck=data/lectures/chapter_7_3_eigenvectors/deck.json
  fi
  python tools/research_execution.py python tools/run_authoring_pilot.py \
    --config experiments/configs/slidemate_pilot_ready_v2.json \
    --deck "$deck" --split dev \
    --output "runs/readiness_v2_${subject}_${run_stamp}" --execute
  result=$?
  print "${subject}: exit ${result}; outputs preserved"
done
