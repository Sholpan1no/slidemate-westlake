"""Summarize diagnostic checks without producing quality scores."""
import collections
import csv
import json
from pathlib import Path
import sys

root=Path('/Users/sholpanamankeldy/Documents/slidemate-evaluation-v1')
sys.path.insert(0,str(root/'src'))
from slidemate.evaluation import rubric
from slidemate.evaluation.schema import read_jsonl, write_json, sha256_file
base=root/'results/eval_v1/pilot2'
version=sys.argv[1] if len(sys.argv)>1 else 'v1'
expected=json.loads((base/'canaries_prepared/expectations.json').read_text())
canary_path=base/(version+'_canaries')/'forms.jsonl'
forms={r['item_id']:r for r in read_jsonl(canary_path)} if canary_path.exists() else {}
sources={item_id:{'run':version+'_canaries','max_tokens':8000} for item_id in forms}
retry_path=base/(version+'_canaries_16000')/'forms.jsonl'
if retry_path.exists():
 for record in read_jsonl(retry_path):
  forms[record['item_id']]=record
  sources[record['item_id']]={'run':version+'_canaries_16000','max_tokens':16000}
canaries=[]
for e in expected:
 r=forms.get(e['item_id']);valid=r is not None and r['status']=='ok'
 answer=r['form'][e['target_check']]['answer'] if valid else None
 canaries.append({**e,**sources.get(e['item_id'],{}),'status':r['status'] if r else 'pending',
  'actual_answer':answer,'caught':answer=='no' if valid else None,
  'target_reason':r['form'][e['target_check']]['reason'] if valid else None,
  'other_no_checks':[k for k in rubric.FORM_KEYS[:-1] if k!=e['target_check'] and r['form'][k]['answer']=='no'] if valid else [],
  'error_kind':r['error_kind'] if r else None})
write_json(base/(version+'_canary_results.json'),canaries)
with (base/(version+'_canary_results.csv')).open('w',encoding='utf-8',newline='') as f:
 fields=['item_id','defect','target_check','expected_answer','actual_answer','caught','status','max_tokens','run','target_reason']
 writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore',lineterminator='\n')
 writer.writeheader();writer.writerows(canaries)
selection=json.loads((base/'selection.json').read_text())
sample_path=base/(version+'_sample')/'forms.jsonl'
sample_forms={r['item_id']:r for r in read_jsonl(sample_path)} if sample_path.exists() else {}
by_system={}
for system in selection['systems']:
 ids=[i['item_id'] for i in selection['items'] if i['system']==system]
 valid=[sample_forms[i] for i in ids if i in sample_forms and sample_forms[i]['status']=='ok']
 by_system[system]={'selected':len(ids),'valid_forms':len(valid),
  'judge_failed':sum(i in sample_forms and sample_forms[i]['status']=='judge_failed' for i in ids),
  'pending':sum(i not in sample_forms for i in ids),
  'no_counts':{k:sum(r['form'][k]['answer']=='no' for r in valid) for k in rubric.FORM_KEYS[:-1]}}
first={r['item_id']:r for r in read_jsonl(root/'results/eval_v1/pilot_8000/forms.jsonl')}
first_valid=[r for r in first.values() if r['status']=='ok']
report={'protocol':version,'status':'diagnostic_pilot_only_not_frozen',
 'canary_valid_forms':sum(c['caught'] is not None for c in canaries),
 'canaries_caught':sum(c['caught'] is True for c in canaries),
 'canaries_missed':[c['item_id'] for c in canaries if c['caught'] is False],
 'canaries_pending_or_failed':[c['item_id'] for c in canaries if c['caught'] is None],
 'systems':by_system,
 'first_pilot':{'valid_forms':len(first_valid),'no_counts':{k:sum(r['form'][k]['answer']=='no' for r in first_valid) for k in rubric.FORM_KEYS[:-1]}},
 'config_sha256':sha256_file(root/'experiments/configs/eval_v1.json'),
 'canary_retry_config_sha256':sha256_file(base/'config.canary_16000.json') if (base/'config.canary_16000.json').exists() else None,
 'canary_token_limits':'Nine initial valid forms used 8000 tokens; the six unresolved canaries were authorized for separate 16000-token retries. Other settings unchanged.',
 'selection_sha256':sha256_file(base/'selection.json'),
 'expectations_sha256':sha256_file(base/'canaries_prepared/expectations.json'),
 'interpretation':'Canaries test sensitivity to explicit injected defects, not false-positive rates or accuracy on naturally generated questions. Controls are recorded but not judged. Canaries are never scored or included in sample counts. All comparisons use latest form records.'}
write_json(base/(version+'_report.json'),report)
print(json.dumps({'protocol':version,'canary_valid_forms':report['canary_valid_forms'],'canaries_caught':report['canaries_caught'],
 'canaries_missed':report['canaries_missed'],'sample_valid':sum(s['valid_forms'] for s in by_system.values()),
 'sample_failed':sum(s['judge_failed'] for s in by_system.values()),'sample_pending':sum(s['pending'] for s in by_system.values())},indent=2))
