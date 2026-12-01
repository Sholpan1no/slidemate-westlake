"""Apply the pre-registered gate to a cohort dir: >=14/15 canaries caught, 0 truncations and 0 failures per 20-question system group."""
import collections, json, sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(root/'src'))
from slidemate.evaluation import rubric
from slidemate.evaluation.schema import read_jsonl, write_json
base = root/'results/eval_v1/pilot2'; run = base/sys.argv[1]
exp = json.loads((base/'canaries_prepared/expectations.json').read_text())
cf = {r['item_id']: r for r in read_jsonl(run/'canaries/forms.jsonl')} if (run/'canaries/forms.jsonl').exists() else {}
can = []
for e in exp:
    r = cf.get(e['item_id']); ok = r is not None and r['status'] == 'ok'
    can.append({'item_id': e['item_id'], 'target': e['target_check'], 'status': r['status'] if r else 'pending',
                'error_kind': r.get('error_kind') if r else None,
                'answer': r['form'][e['target_check']]['answer'] if ok else None,
                'reason': r['form'][e['target_check']]['reason'] if ok else None,
                'other_no': [k for k in rubric.FORM_KEYS[:-1] if ok and k != e['target_check'] and r['form'][k]['answer'] == 'no']})
sel = json.loads((base/'selection.json').read_text())
sf = {r['item_id']: r for r in read_jsonl(run/'sample/forms.jsonl')} if (run/'sample/forms.jsonl').exists() else {}
sys_ = {}
for s in sel['systems']:
    ids = [i['item_id'] for i in sel['items'] if i['system'] == s]
    rs = [sf.get(i) for i in ids]
    sys_[s] = {'selected': len(ids), 'ok': sum(bool(r) and r['status'] == 'ok' for r in rs),
               'truncated': sum(bool(r) and r.get('error_kind') == 'truncated' for r in rs),
               'failed': sum(bool(r) and r['status'] != 'ok' for r in rs), 'pending': sum(r is None for r in rs),
               'no_counts': dict(collections.Counter(k for r in rs if r and r['status'] == 'ok' for k in rubric.FORM_KEYS[:-1] if r['form'][k]['answer'] == 'no'))}
caught = sum(c['answer'] == 'no' for c in can)
gate = {'canaries_caught': caught, 'canary_truncations': sum(c['error_kind'] == 'truncated' for c in can),
        'canaries_ok': caught >= 14,
        'systems_ok': all(v['truncated'] == 0 and v['failed'] == 0 and v['pending'] == 0 for v in sys_.values())}
gate['pass'] = gate['canaries_ok'] and gate['systems_ok']
rep = {'gate': gate, 'systems': sys_, 'canaries': can}
write_json(run/'gate_report.json', rep)
print(json.dumps({'gate': gate, 'systems': {k: {x: v[x] for x in ('ok', 'truncated', 'failed', 'pending')} for k, v in sys_.items()},
                  'missed': [(c['item_id'], c['status'], c['answer']) for c in can if c['answer'] != 'no']}, indent=1))
