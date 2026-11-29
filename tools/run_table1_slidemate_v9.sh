#!/bin/zsh
# Table 1 main run, one lecture per call: SlideMate v9 protocol (stop at 104
# accepted, cap 140 candidates, verbatim dedup incl. number-only variants). Launched by the operator.
#
#   zsh tools/run_table1_slidemate_v9.sh <lecture_id>     # run one lecture
#   zsh tools/run_table1_slidemate_v9.sh --list           # show lecture ids
#
# The two lectures used to tune the protocol are forced to split=dev; the
# others run as split=test. A new timestamped output folder is used each time.
set -u
cd "${0:A:h:h}"
manifest=artifacts/plain-llm-list-20261127/manifest.json
config=experiments/configs/slidemate_single_lecture_v9.json
tuned=(list-01-5f80684e5b mit-21h-009-s14-lec12)

if [[ $# -ne 1 ]]; then
  print -u2 "usage: $0 <lecture_id> | --list"; exit 2
fi
if [[ "$1" == --list ]]; then
  python -c "import json; [print(l['lecture_id'], l['pages'], 'pages', l['source_filename'], sep='\t') for l in json.load(open('$manifest'))['lectures']]"
  exit 0
fi
lecture=$1
deck=$(python -c "import json,sys; m=[l for l in json.load(open('$manifest'))['lectures'] if l['lecture_id']==sys.argv[1]]; print(m[0]['deck_path'] if m else '')" "$lecture")
if [[ -z "$deck" ]]; then
  print -u2 "unknown lecture id: $lecture (use --list)"; exit 2
fi
split=test
(( ${tuned[(Ie)$lecture]} )) && split=dev
output="runs/$(date +%Y-%m-%d_%H%M%S)_slidemate_v9_${lecture}"
print "lecture=$lecture split=$split output=$output"
python tools/research_execution.py python tools/run_authoring_pilot.py \
  --config "$config" --deck "$deck" --split "$split" --output "$output" --execute
result=$?
print "$lecture: exit $result; outputs in $output"
exit $result
