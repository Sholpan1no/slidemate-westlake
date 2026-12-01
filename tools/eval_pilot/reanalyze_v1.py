"""Recompute the frozen v1 result from each item's first substantive judge record.

Transport errors can be followed by a fresh response because no judgment was returned.
A later successful response after invalid_form or truncated is not selected. This
script makes no model calls and writes only to the ignored results directory.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from slidemate.evaluation.aggregate import aggregate, lecture_table  # noqa: E402
from slidemate.evaluation.schema import ScoredItem, read_jsonl  # noqa: E402
from slidemate.evaluation.score import score  # noqa: E402


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def select_forms(source, destination):
    records = defaultdict(list)
    for line in source.open(encoding='utf-8'):
        record = json.loads(line)
        records[record['item_id']].append(record)
    chosen = {}
    later_successes = []
    for item_id, attempts in records.items():
        substantive = [record for record in attempts if record.get('error_kind') != 'transport']
        selected = substantive[0] if substantive else attempts[-1]
        chosen[item_id] = selected
        if selected['status'] == 'judge_failed' and attempts[-1]['status'] == 'ok':
            later_successes.append(item_id)
    with destination.open('w', encoding='utf-8') as stream:
        for item_id in sorted(chosen):
            stream.write(json.dumps(chosen[item_id], ensure_ascii=False,
                                    sort_keys=True, separators=(',', ':')) + '\n')
    return {
        'rule': 'First non-transport form per item; transport-only retries are allowed.',
        'source_forms_sha256': digest(source),
        'selected_forms_sha256': digest(destination),
        'selected_items': len(chosen),
        'statuses': dict(Counter(record['status'] for record in chosen.values())),
        'later_content_successes_excluded': len(later_successes),
        'later_content_successes_excluded_by_system': dict(Counter(
            item_id.split(':', 1)[0] for item_id in later_successes)),
    }


def sensitivity(scored):
    indexed = {(row['system'], row['lecture_id']): row for row in lecture_table(scored)}
    result = {}
    for metric, worst_target, best_baseline in [('diag', -2, 2), ('apply_plus', 0, 100)]:
        result[metric] = {}
        for baseline in ('plain_llm', 'bloom_cot', 'notebooklm'):
            differences = []
            for (system, lecture_id), target in indexed.items():
                if system != 'slidemate':
                    continue
                other = indexed[baseline, lecture_id]
                target_value = (target[metric] * target['n_scored']
                                + worst_target * target['n_judge_failed']) / (
                                    target['n_scored'] + target['n_judge_failed'])
                other_value = (other[metric] * other['n_scored']
                               + best_baseline * other['n_judge_failed']) / (
                                   other['n_scored'] + other['n_judge_failed'])
                differences.append(target_value - other_value)
            result[metric][baseline] = {
                'mean_difference_lower_bound': sum(differences) / len(differences),
                'lectures_target_better_lower_bound': sum(value > 0 for value in differences),
                'n_lectures': len(differences),
                'minimum_lecture_difference_lower_bound': min(differences),
            }
    return {
        'method': ('Assign each missing SlideMate form the worst allowed value and each missing '
                   'baseline form the best allowed value within its lecture. Excluded generation '
                   'slots remain outside quality denominators.'),
        'results': result,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=ROOT,
                        help='Repository with the frozen lecture deck artifacts')
    args = parser.parse_args()
    base = ROOT / 'results/eval_v1'
    out = base / 'v1_first_content'
    out.mkdir(parents=True, exist_ok=True)
    source_forms = base / 'full/judge/forms.jsonl'
    forms = out / 'forms.first_content.jsonl'
    selection = select_forms(source_forms, forms)
    write_json(out / 'selection.json', selection)
    config = ROOT / 'experiments/configs/eval_v1.json'
    scored = score(config, base / 'prepared/items.jsonl', base / 'prepared/lectures.jsonl',
                   forms, out, root=args.source_root)
    aggregate(config, out / 'scored.jsonl', out, root=args.source_root)
    write_json(out / 'sensitivity.json', sensitivity(scored))
    print(json.dumps({'selection': selection,
                      'scored_sha256': digest(out / 'scored.jsonl'),
                      'sensitivity_sha256': digest(out / 'sensitivity.json')}, indent=2))


if __name__ == '__main__':
    main()
