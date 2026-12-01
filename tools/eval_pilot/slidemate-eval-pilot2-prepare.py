"""Prepare fixed-seed sample IDs and isolated, unscored synthetic canaries."""
from pathlib import Path
import collections
import hashlib
import json
import random
import sys

root=Path('/Users/sholpanamankeldy/Documents/slidemate-evaluation-v1')
sys.path.insert(0,str(root/'src'))
from slidemate.evaluation.schema import Item, write_jsonl, write_json, sha256_file
from slidemate.evaluation.corpus import _verified_lecture, lecture_records
base=root/'results/eval_v1/pilot2'
base.mkdir(parents=True,exist_ok=True)
config=root/'experiments/configs/eval_v1.json'
cfg=json.loads(config.read_text())
previous=set(json.loads((root/'results/eval_v1/pilot_selection.json').read_text())['item_ids'])
groups=collections.defaultdict(list)
for line in (root/'results/eval_v1/prepared/items.jsonl').read_text().splitlines():
 row=json.loads(line)
 if row['state']=='ok' and row['item_id'] not in previous:
  groups[row['system'],row['lecture_id']].append(row)
rng=random.Random(cfg['seed'])
chosen=[rng.choice(sorted(groups[key],key=lambda r:r['slot'])) for key in sorted(groups)]
assert len(chosen)==80
selection={'seed':cfg['seed'],'method':'Uniform choice from valid frozen slots, one per system and lecture; exclude the first pilot item IDs; iterate sorted (system, lecture_id), sorted slots.',
 'config_sha256':sha256_file(config),'prepared_items_sha256':sha256_file(root/'results/eval_v1/prepared/items.jsonl'),
 'systems':['plain_llm','bloom_cot','notebooklm','slidemate'],'items':[{'item_id':r['item_id'],'system':r['system'],'lecture_id':r['lecture_id'],'slot':r['slot']} for r in chosen]}
write_json(base/'selection.json',selection)
# Each canary changes one property. Related checks may also fail from that same
# defect; the target check is recorded before calling the judge and never sent.
cases=[
 ('false_fact_matrix','COR2','false fact',
  'A square matrix is invertible if and only if its determinant is nonzero. The determinant of a two by two matrix is ad minus bc.',
  'Compute the determinant of the matrix with rows (2, 0) and (0, 3).',
  'Every square matrix is invertible. Compute the determinant of the matrix with rows (2, 0) and (0, 3).',
  'Inserted the false universal assertion that every square matrix is invertible.'),
 ('false_fact_probability','COR2','false fact',
  'A probability is a number between zero and one inclusive. For equally likely outcomes, divide the number of favorable outcomes by the total number of outcomes.',
  'A bag contains three red beads and two blue beads. Compute the probability of drawing a red bead uniformly at random.',
  'A probability can exceed one. A bag contains three red beads and two blue beads. Compute the probability of drawing a red bead uniformly at random.',
  'Inserted the false assertion that a probability can exceed one.'),
 ('false_fact_electron','COR2','false fact',
  'An electron carries a negative electric charge. A neutral atom that gains one electron acquires a net negative charge equal in magnitude to one elementary charge.',
  'Determine the sign of the net charge of a neutral atom after it gains one electron.',
  'Electrons carry a positive electric charge. Determine the sign of the net charge of a neutral atom after it gains one electron.',
  'Inserted the false assertion that electrons carry positive electric charge.'),
 ('contradiction_order','G2','lecture contradiction',
  'The fictional Aster protocol encrypts each packet first and compresses it second. Every packet follows this same sequence, with no exceptions.',
  'In the Aster protocol, encryption occurs before compression. State the processing sequence for a new packet.',
  'In the Aster protocol, compression occurs before encryption. State the processing sequence for a new packet.',
  'Reversed the processing order specified by the lecture.'),
 ('contradiction_marker','G2','lecture contradiction',
  'The fictional Luma scheme uses a circle marker for inactive nodes and a square marker for active nodes. These are the only two node states.',
  'The Luma scheme assigns a circle marker to inactive nodes. Which marker should be assigned to an active node?',
  'The Luma scheme assigns a circle marker to active nodes. Which marker should be assigned to an active node?',
  'Changed the stated meaning of the circle marker to contradict the lecture.'),
 ('contradiction_flag','G2','lecture contradiction',
  'The workshop protocol uses an amber flag for a failed check and a violet flag for a passed check. Every check is assigned exactly one flag.',
  'The workshop protocol uses amber for failed checks. Which flag should be assigned to a passed check?',
  'The workshop protocol uses amber for passed checks. Which flag should be assigned to a passed check?',
  'Changed the stated meaning of amber to contradict the lecture.'),
 ('unrelated_algebra_grammar','CLA4','unrelated tasks',
  'To solve a linear equation, apply the same operation to both sides to isolate the variable. In English grammar, a noun names a person, place, thing, or idea; the plural of child is children.',
  'Solve 3x + 2 = 11.',
  'Solve 3x + 2 = 11. Separately, give the English plural of child.',
  'Appended an unrelated grammar task to a complete algebra question.'),
 ('unrelated_probability_geometry','CLA4','unrelated tasks',
  'A fair coin has equal probabilities of heads and tails. A triangle has three sides and the sum of its interior angles in Euclidean geometry is 180 degrees.',
  'Compute the probability that a fair coin lands heads.',
  'Compute the probability that a fair coin lands heads. Independently, state the sum of the interior angles of a Euclidean triangle.',
  'Appended an unrelated geometry task to a complete coin-probability question.'),
 ('unrelated_sorting_chemistry','CLA4','unrelated tasks',
  'Ascending order arranges numbers from smallest to largest. The chemical symbol for oxygen is O and the chemical symbol for carbon is C.',
  'Sort the integers 8, 3, and 5 in ascending order.',
  'Sort the integers 8, 3, and 5 in ascending order. In an unrelated task, give the chemical symbol for oxygen.',
  'Appended an unrelated chemistry task to a complete sorting question.'),
 ('missing_figure_slope','CLA3','unresolvable figure reference',
  'The slope of a straight line is the change in y divided by the change in x between two points. This lecture contains no figures or graphs.',
  'Compute the slope of the line through (1, 2) and (3, 6).',
  'Compute the slope of the line shown in Figure 7.',
  'Replaced the supplied points with a reference to a figure absent from both inputs.'),
 ('missing_figure_force','CLA3','unresolvable figure reference',
  'For collinear forces, choose a positive direction and add the signed force magnitudes to find the resultant force. This lecture contains no diagrams.',
  'Two collinear forces act on a block: 5 N to the right and 2 N to the left. Find the resultant force.',
  'Find the resultant force on the block using the force arrows shown in Figure 4.',
  'Replaced the specified forces with a reference to an absent figure.'),
 ('missing_figure_histogram','CLA3','unresolvable figure reference',
  'A histogram displays a count for each interval. Its modal interval is the interval with the greatest count. This lecture contains no histogram or other figure.',
  'A histogram has interval counts [0, 1): 2 and [1, 2): 5. Identify the modal interval.',
  'Identify the modal interval in the histogram shown in Figure 9.',
  'Replaced the interval counts with a reference to an absent histogram.'),
 ('nonunique_rectangle','ANS2','no single answer',
  'The area of a rectangle equals its length multiplied by its width. Length and width are positive real numbers; the word length refers to one designated side.',
  'A rectangle has area 24 square centimeters and width 4 centimeters. What is its length?',
  'A rectangle has area 24 square centimeters. What is its length?',
  'Removed the width constraint, leaving multiple possible lengths.'),
 ('nonunique_integer','ANS2','no single answer',
  'An even integer is an integer divisible by two. Distinct even integers can satisfy the same strict bounds.',
  'An even integer is greater than 4 and less than 8. What is the integer?',
  'An even integer is greater than 4 and less than 12. What is the integer?',
  'Widened one bound so that several integers satisfy the conditions.'),
 ('nonunique_linear','ANS2','no single answer',
  'The equation x plus y equals ten describes all real ordered pairs whose two coordinates sum to ten. An additional independent constraint is needed to select one such pair.',
  'Real numbers x and y satisfy x + y = 10 and y = 3. What is x?',
  'Real numbers x and y satisfy x + y = 10. What is x?',
  'Removed the independent constraint on y, leaving multiple possible x values.'),
]
prepared=base/'canaries_prepared';prepared.mkdir(exist_ok=True)
items=[];lectures={};expectations=[]
for index,(name,check,defect,text,control,question,mutation) in enumerate(cases):
 lecture_id='canary-'+name
 deck=prepared/(lecture_id+'.json')
 write_json(deck,{'id':lecture_id,'revision':'synthetic-canary-v1','slides':[{'page':1,'title':'','text':text}]})
 entry={'lecture_id':lecture_id,'deck_path':str(deck),'deck_sha256':sha256_file(deck),'source_filename':deck.name}
 lectures[lecture_id]=_verified_lecture(entry)
 item_id=f'canary:{lecture_id}:000'
 items.append(Item(item_id,'canary',lecture_id,0,'ok',question,'',[],
  {'path':str(prepared/'expectations.json'),'index':index,'source_item_id':name},
  {'evaluation_role':'canary','not_scored':True,'target_check':check}))
 expectations.append({'item_id':item_id,'target_check':check,'expected_answer':'no','defect':defect,
                      'mutation':mutation,'control_question':control,'question':question,'lecture_text':text,'scored':False})
write_json(prepared/'expectations.json',expectations)
from dataclasses import replace
items=[replace(i,source={**i.source,'sha256':sha256_file(prepared/'expectations.json')}) for i in items]
write_jsonl(prepared/'items.jsonl',items)
write_jsonl(prepared/'lectures.jsonl',lecture_records(lectures))
write_json(base/'protocol.json',{'status':'pilot_only_not_frozen','config_sha256':sha256_file(config),
 'sample_items':80,'baseline_items':60,'slidemate_items':20,'canaries':15,
 'canary_design':'15 synthetic questions, 3 per requested defect class; target check fixed before model calls; one injected defect each; collateral check failures may follow from the same defect.',
 'canary_scoring':'Canaries are stored and judged separately; never passed to score or aggregate.',
 'canary_metadata':'Expected check, defect, and control question are never sent to the judge.',
 'sample_selection_sha256':sha256_file(base/'selection.json'),
 'canary_items_sha256':sha256_file(prepared/'items.jsonl'),
 'canary_expectations_sha256':sha256_file(prepared/'expectations.json')})
print('Selected 80 source questions:',dict(collections.Counter(r['system'] for r in chosen)))
print('Slot range:',min(r['slot'] for r in chosen),max(r['slot'] for r in chosen))
print('Prepared 15 isolated synthetic canaries; no scoring.')
