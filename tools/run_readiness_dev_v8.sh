#!/bin/zsh
# Dev-only pilot of the v8 launch protocol: generate until 24 accepted, cap 32
# candidates (same ratio as the 104/140 main run). Verbatim-only duplicate rule.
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
    --config experiments/configs/slidemate_pilot_v8.json \
    --deck "$deck" --split dev \
    --output "runs/readiness_v8_${subject}_${run_stamp}" --execute
  print "v8/${subject}: exit $?; outputs preserved"
done
