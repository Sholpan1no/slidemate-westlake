#!/usr/bin/env python3
"""Report pilot outcomes and fail closed when any planned question is not ok."""
import json
from pathlib import Path
import sys


def check(output, lecture):
    root = Path(output)
    config = json.loads((root/'config.json').read_text())
    path = root/lecture/'items.json'
    items = json.loads(path.read_text()) if path.exists() else []
    counts = {s: sum(i['status'] == s for i in items) for s in ('ok', 'flagged', 'invalid', 'error')}
    passed = len(items) == config['budget'] and all(
        i.get('status') == 'ok' and i.get('task') and
        i['task'].get('question') and i['task'].get('reference_answer') and
        not i['task'].get('flagged') for i in items)
    report = {'items': str(path.resolve()), 'counts': counts, 'planned': config['budget'],
              'pipeline_gate_passed': bool(passed), 'independent_quality_review': 'still required'}
    (root/'pilot_gate.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(check(*sys.argv[1:]))
