#!/bin/zsh
# Dev-only: 12 candidates per lecture, then 24 candidates targeting 12 accepted.
# Never launches a 104-slot run. All four outputs remain independent.
set -u
cd "${0:A:h:h}"
run_stamp=$(date +%Y%m%d_%H%M%S)
for profile in ready reserve; do
for subject in history math; do
  if [[ "$subject" == history ]]; then
    deck=data/lectures/mit_21h009_atlantic_revolutions/deck.json
  else
    deck=data/lectures/chapter_7_3_eigenvectors/deck.json
  fi
  python tools/research_execution.py python tools/run_authoring_pilot.py \
    --config "experiments/configs/slidemate_pilot_${profile}_v7.json" \
    --deck "$deck" --split dev \
    --output "runs/readiness_v7_${profile}_${subject}_${run_stamp}" --execute
  result=$?
  print "${profile}/${subject}: exit ${result}; outputs preserved"
done
done
