import collections,csv,json,math,statistics,sys
from pathlib import Path
root=Path('/Users/sholpanamankeldy/Documents/slidemate-evaluation-v1');base=root/'results/eval_v1/pilot2';out=base/'option_b'
sys.path.insert(0,str(root/'src'))
from slidemate.evaluation.rubric import FORM_KEYS
from slidemate.evaluation.schema import read_jsonl,write_json,sha256_file

def records(path):return read_jsonl(path) if path.exists() else []
def indexed(rows):
 result={r['item_id']:r for r in rows}
 if len(result)!=len(rows):raise ValueError('Repeated items cannot be used for option B acceptance')
 return result
sample=indexed(records(out/'sample/forms.jsonl'));canary=indexed(records(out/'canaries/forms.jsonl'))
selection=json.loads((base/'selection.json').read_text());expected=json.loads((base/'canaries_prepared/expectations.json').read_text())
controls=json.loads((base/'option_a_cohort_proposal.json').read_text())['valid_thinking_controls']
reference={r['item_id']:r for r in records(base/'v1_sample/forms.jsonl')}
systems={}
for system in selection['systems']:
 ids=[r['item_id'] for r in selection['items'] if r['system']==system]
 available=[sample[i] for i in ids if i in sample]
 trunc=sum(r['error_kind']=='truncated' for r in available)
 systems[system]={'n_planned':len(ids),'n_completed':len(available),'n_valid':sum(r['status']=='ok' for r in available),
 'n_truncated':trunc,'n_other_failed':sum(r['status']!='ok' and r['error_kind']!='truncated' for r in available),
 'truncation_rate_percent':100*trunc/len(ids),'observed_truncation_gate_met':trunc/len(ids)<=.01 if len(available)==len(ids) else None}
results=[]
for e in expected:
 r=canary.get(e['item_id']);valid=r is not None and r['status']=='ok'
 a=r['form'][e['target_check']]['answer'] if valid else None
 results.append({**e,'actual_answer':a,'caught':a=='no' if valid else None,'status':r['status'] if r else 'pending',
 'error_kind':r['error_kind'] if r else None,'target_reason':r['form'][e['target_check']]['reason'] if valid else None})
write_json(out/'canary_results.json',results)
with (out/'canary_results.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=['item_id','defect','target_check','actual_answer','caught','status','target_reason'],extrasaction='ignore');w.writeheader();w.writerows(results)
agreement={}
for check in FORM_KEYS[:-1]:
 pairs=[(reference[i]['form'][check]['answer'],sample[i]['form'][check]['answer']) for i in controls if i in sample and sample[i]['status']=='ok']
 agree=sum(a==b for a,b in pairs)
 agreement[check]={'n_planned':20,'n_comparable':len(pairs),'n_unresolved':20-len(pairs),'n_agree':agree,
 'agreement_percent_comparable':100*agree/len(pairs) if pairs else None,
 'agreement_percent_all_planned':100*agree/20,'yes_to_no':sum(a=='yes' and b=='no' for a,b in pairs),'no_to_yes':sum(a=='no' and b=='yes' for a,b in pairs)}
calls=records(out/'canaries/calls.jsonl')+records(out/'sample/calls.jsonl')
def timing(rows):
 xs=sorted(r['latency_ms']/1000 for r in rows)
 return {'n_calls':len(xs),'mean_s':statistics.mean(xs) if xs else None,'median_s':statistics.median(xs) if xs else None,'p95_s':xs[math.ceil(.95*len(xs))-1] if xs else None,'max_s':max(xs) if xs else None}
with (out/'call_times.csv').open('w',newline='',encoding='utf-8') as f:
 w=csv.DictWriter(f,fieldnames=['item_id','tag','status','error_kind','latency_ms','attempts'],extrasaction='ignore');w.writeheader();w.writerows(calls)
caught=sum(r['caught'] is True for r in results)
complete=len(sample)==80 and len(canary)==15
report={'status':'completed' if complete else 'running','protocol_frozen':False,'model':'glm-flash','max_tokens':32000,'timeout_s':600,'workers':2,'processes':1,
 'config_sha256':sha256_file(out/'config.json'),'systems':systems,'canaries_caught':caught,'canaries_total':15,'canaries_valid':sum(r['caught'] is not None for r in results),
 'canary_truncations':sum(r['error_kind']=='truncated' for r in canary.values()),
 'canary_truncation_rate_percent':100*sum(r['error_kind']=='truncated' for r in canary.values())/15,
 'canary_gate_met':caught>=14 if len(canary)==15 else None,'agreement_with_fixed_20_thinking_controls':agreement,
 'time_per_call':timing(calls),'time_per_call_by_group':{s:timing([r for r in calls if r['item_id'].split(':')[0]==s]) for s in ['canary',*selection['systems']]},
 'all_valid':all(r['status']=='ok' for r in [*sample.values(),*canary.values()]) if complete else None,
 'observed_truncation_gate_met':all(s['observed_truncation_gate_met'] for s in systems.values()) if complete else None,
 'limitations':['Observed <=1% with only 20 items per system requires zero truncations; it does not establish a population truncation rate <=1%.','All planned items remain in denominators. No post-failure reruns are included. Existing provider transport retries and at-most-one form repair remain recorded.','Agreement with thinking forms measures consistency, not ground-truth accuracy. Canaries are never quality-scored.']}
write_json(out/'report.json',report)
print(json.dumps({'status':report['status'],'source_completed':len(sample),'source_valid':sum(r['status']=='ok' for r in sample.values()),'canary_completed':len(canary),'canaries_caught':caught,'canary_failed':sum(r['status']!='ok' for r in canary.values())},indent=2))
