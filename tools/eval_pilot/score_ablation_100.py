"""Score valid ablation items while reporting failures for every fixed slot."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARMS = ('full', 'no_critic', 'no_bloom', 'no_evidence', 'no_open')
def rates(forms):
    """Compute quality means over valid forms; None marks an excluded failure."""
    good = [form for form in forms if form is not None]
    n = len(good)
    if not n:
        raise ValueError('no valid forms')
    return {
        'bloom_apply_plus_pct': 100 * sum(f.get('bloom_apply_plus') is True for f in good) / n,
        'grounded_in_lecture_pct': 100 * sum(f.get('grounded_in_lecture') is True for f in good) / n,
        'has_exact_quote_pct': 100 * sum(f.get('has_exact_quote') is True for f in good) / n,
        'diagnostic_value_mean': sum(f.get('diagnostic_value', 0) for f in good) / n,
        'diagnostic_value_2_pct': 100 * sum(f.get('diagnostic_value') == 2 for f in good) / n,
        'is_open_ended_pct': 100 * sum(f.get('is_open_ended') is True for f in good) / n,
    }


def main():
    out = ROOT / 'results/ablation_100'
    slots = json.loads((out / 'selection.json').read_text())['slots']
    if len(slots) != 100 or len({s['lecture_id'] for s in slots}) != 20:
        raise ValueError('cohort must have 100 slots across 20 lectures')
    rows = []
    item_rows = []
    forms_by_arm = {}
    for arm in ARMS:
        forms = []
        statuses = {}
        for slot in slots:
            name = slot['item_id'].replace(':', '__') + '.json'
            generated_path = out / 'generation' / arm / name
            judged_path = out / 'judge' / arm / name
            generated = json.loads(generated_path.read_text()) if generated_path.exists() else None
            judged = json.loads(judged_path.read_text()) if judged_path.exists() else None
            generation_status = generated['status'] if generated else 'missing'
            judge_status = judged['status'] if judged else 'missing'
            if judge_status == 'ok' and generation_status not in ('ok', 'flagged'):
                raise ValueError(f'inconsistent status for {arm} {name}')
            form = judged['form'] if judge_status == 'ok' else None
            forms.append(form)
            item_rows.append({
                'arm': arm, 'item_id': slot['item_id'], 'lecture_id': slot['lecture_id'],
                'generation_status': generation_status, 'judge_status': judge_status,
                **{key: form.get(key) if form is not None else None for key in (
                    'bloom_apply_plus', 'target_bloom_met', 'grounded_in_lecture',
                    'has_exact_quote', 'diagnostic_value', 'is_open_ended')},
            })
            statuses[(generation_status, judge_status)] = statuses.get((generation_status, judge_status), 0) + 1
        row = {'arm': arm, 'n_slots': len(slots),
               'n_generated': sum(count for (generation, _), count in statuses.items()
                                  if generation in ('ok', 'flagged')),
               'n_judged': sum(count for (_, judged), count in statuses.items() if judged == 'ok'),
               **rates(forms)}
        forms_by_arm[arm] = forms
        rows.append(row)
        print(json.dumps({'arm': arm, 'statuses': {f'{a}/{b}': n for (a, b), n in statuses.items()},
                          'metrics': row}, sort_keys=True))
    metric_keys = tuple(rates(forms_by_arm['full']))
    for row in rows:
        paired = [(reference, candidate) for reference, candidate in
                  zip(forms_by_arm['full'], forms_by_arm[row['arm']])
                  if reference is not None and candidate is not None]
        reference_rates = rates([reference for reference, _ in paired])
        candidate_rates = rates([candidate for _, candidate in paired])
        row['n_paired_with_full'] = len(paired)
        row.update({'paired_delta_full_minus_arm_' + key:
                    reference_rates[key] - candidate_rates[key] for key in metric_keys})
    with (out / 'ablation_table.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[-1]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (out / 'ablation_table.json').write_text(json.dumps(rows, indent=2, sort_keys=True) + '\n')
    with (out / 'item_scores.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(item_rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(item_rows)


if __name__ == '__main__':
    main()
