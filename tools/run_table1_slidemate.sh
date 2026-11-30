#!/bin/zsh
# Table 1 authoring run, one lecture per call.
# Launched by the operator.
#   v16 (default): v14 with one Questioner call per concept for all its slots.
#   v15: v14 with prior questions included in each Questioner request.
#   v14: v13 generation; one read-only Critic review per candidate,
#                  then exact and number-masked near dedup in allocation order.
#   v13: 130 fixed slots, first 104 distinct question+stimulus texts selected.
#                  Exact repeats are recorded after generation, without model calls.
#   v12: 104 fixed slots, source catalog and one Questioner draft per slot;
#                  no per-question Critic, planning gates, or quality-based refill.
#                  The Curator selects supported kinds; prior questions are not re-sent.
#   v10: v8 + no exact plan-text check; keep accepted questions without semantic reranking
#   v8:  duplicates are gross near-verbatim repeats only (number-only variants allowed)
#   v9:  number-only variants of an accepted task also count as repeats
#
#   zsh tools/run_table1_slidemate.sh <lecture_id> [v16|v15|v14|v13|v12|v10|v8|v9]   # run one lecture
#   zsh tools/run_table1_slidemate.sh --list                 # show lecture ids
#
# Lectures used to tune the protocol are forced to split=dev; the others
# run as split=test. A new timestamped output folder is used each time.
set -u
cd "${0:A:h:h}"
manifest=artifacts/plain-llm-list-20261127/manifest.json
tuned=(list-01-5f80684e5b mit-21h-009-s14-lec12 stanford-cs106a-2010-graphical-structures bnu-cross-2006-lec04)

if [[ $# -lt 1 || $# -gt 2 ]]; then
  print -u2 "usage: $0 <lecture_id> [v16|v15|v14|v13|v12|v10|v8|v9] | --list"; exit 2
fi
protocol=${2:-v15}
if [[ "$protocol" != v8 && "$protocol" != v9 && "$protocol" != v10 && "$protocol" != v12 && "$protocol" != v13 && "$protocol" != v14 && "$protocol" != v15 && "$protocol" != v16 ]]; then
  print -u2 "protocol must be v16, v15, v14, v13, v12, v10, v8 or v9"; exit 2
fi
config=experiments/configs/slidemate_single_lecture_${protocol}.json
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
output="runs/$(date +%Y-%m-%d_%H%M%S)_slidemate_${protocol}_${lecture}"
print "lecture=$lecture protocol=$protocol split=$split output=$output"
python tools/research_execution.py python tools/run_authoring_pilot.py \
  --config "$config" --deck "$deck" --split "$split" --output "$output" --execute
result=$?
print "$lecture: exit $result; outputs in $output"
exit $result
