"""Equal-lecture aggregation and deterministic rubric-derived comparisons."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

from slidemate.experiments.stats import bootstrap_ci, holm_correction, mean, wilcoxon_signed_rank

from .rubric import BLOOM_LEVELS
from .schema import ScoredItem, json_dumps, read_jsonl, resolve_path, write_json, write_jsonl

METRICS = ('sup', 'con', 'apply_plus', 'corr', 'ans', 'clar', 'diag')
DIMENSIONS = {'corr': 'correctness', 'ans': 'answerability', 'clar': 'clarity', 'diag': 'diagnostic'}
COUNTS = ('n_slots', 'n_ok', 'n_failed', 'n_excluded', 'n_judge_failed', 'n_scored',
          'n_sup_unverified', 'n_con_unverified')


def lecture_table(rows):
    groups = defaultdict(list)
    for row in rows:
        if row.state not in ('ok', 'failed', 'excluded', 'judge_failed'):
            raise ValueError(f'{row.item_id}: unknown scored state {row.state!r}')
        groups[row.system, row.lecture_id].append(row)
    table = []
    for (system, lecture_id), group in sorted(groups.items()):
        group = sorted(group, key=lambda row: row.item_id)
        counts = Counter(row.state for row in group)
        scored = [row for row in group if row.state in ('ok', 'failed')]
        result = {'system': system, 'lecture_id': lecture_id, 'n_slots': len(group),
                  **{f'n_{state}': counts[state] for state in ('ok', 'failed', 'excluded', 'judge_failed')},
                  'n_scored': len(scored)}
        for metric, field in [('sup', 'supported'), ('con', 'contradicted'), ('apply_plus', 'apply_plus')]:
            value = mean(getattr(row, field) for row in scored)
            result[metric] = None if value is None else 100 * value
        for metric, dimension in DIMENSIONS.items():
            result[metric] = mean(row.scores[dimension] for row in scored)
        blooms = Counter('failed' if row.state == 'failed' else row.bloom_level for row in scored)
        result['bloom_counts'] = {level: blooms[level] for level in (*BLOOM_LEVELS, 'failed')}
        result['n_sup_unverified'] = sum(row.sup_unverified for row in scored)
        result['n_con_unverified'] = sum(row.con_unverified for row in scored)
        table.append(result)
    return table


def system_table(lectures, *, seed):
    groups = defaultdict(list)
    for row in lectures:
        groups[row['system']].append(row)
    table = []
    for system, group in sorted(groups.items()):
        group = sorted(group, key=lambda row: row['lecture_id'])
        result = {'system': system, 'n_lectures_present': len(group),
                  'n_lectures_scored': sum(row['n_scored'] > 0 for row in group)}
        result.update({name: sum(row[name] for row in group) for name in COUNTS})
        for metric in METRICS:
            values = [row[metric] for row in group if row['n_scored'] > 0]
            result[metric] = mean(values)
            result[f'{metric}_ci'] = bootstrap_ci(values, n_boot=10000, seed=seed)
        result['bloom_counts'] = {level: sum(row['bloom_counts'][level] for row in group)
                                  for level in (*BLOOM_LEVELS, 'failed')}
        result['complete'] = result['n_judge_failed'] == 0
        table.append(result)
    return table


def comparisons(lectures, *, target, baselines, seed):
    indexed = {(row['system'], row['lecture_id']): row for row in lectures}
    output = []
    for baseline in baselines:
        usable = sorted({lecture for system, lecture in indexed if system == target
                         and (baseline, lecture) in indexed
                         and indexed[target, lecture]['n_scored'] > 0
                         and indexed[baseline, lecture]['n_scored'] > 0})
        if not usable:
            continue
        columns = {}
        for metric in METRICS:
            target_values = [indexed[target, lecture][metric] for lecture in usable]
            baseline_values = [indexed[baseline, lecture][metric] for lecture in usable]
            differences = [left - right for left, right in zip(target_values, baseline_values)]
            columns[metric] = {
                'mean_diff': mean(differences),
                'bootstrap_ci': bootstrap_ci(differences, n_boot=10000, seed=seed),
                'wilcoxon_signed_rank': wilcoxon_signed_rank(target_values, baseline_values),
                'k_better': sum(value < 0 if metric == 'con' else value > 0 for value in differences),
                'p_holm': None,
            }
        names = [metric for metric in METRICS if columns[metric]['wilcoxon_signed_rank']['p_two_sided'] is not None]
        adjusted = holm_correction(columns[metric]['wilcoxon_signed_rank']['p_two_sided'] for metric in names)
        for metric, value in zip(names, adjusted):
            columns[metric]['p_holm'] = value
        output.append({'target': target, 'baseline': baseline, 'n_lectures': len(usable),
                       'lectures': usable, 'columns': columns})
    return output


def win_tie_loss(rows, *, target, baselines, seed):
    groups = defaultdict(list)
    for row in rows:
        if row.state in ('ok', 'failed'):
            groups[row.system, row.lecture_id].append(row)
    output = []
    for baseline in baselines:
        usable = sorted({lecture for system, lecture in groups if system == target and (baseline, lecture) in groups})
        if not usable:
            continue
        lectures = []
        total = {'wins': 0, 'ties': 0, 'losses': 0}
        for lecture in usable:
            def ordered(system):
                return sorted(groups[system, lecture], key=lambda row: hashlib.sha256(
                    f'{seed}:{lecture}:{system}:{row.item_id}'.encode('utf-8')).hexdigest())
            counts = {'wins': 0, 'ties': 0, 'losses': 0}
            for left, right in zip(ordered(target), ordered(baseline)):
                key = 'wins' if left.composite > right.composite else 'ties' if left.composite == right.composite else 'losses'
                counts[key] += 1
            lectures.append({'lecture_id': lecture, **counts})
            for key in total:
                total[key] += counts[key]
        output.append({'target': target, 'baseline': baseline, 'n_lectures': len(usable),
                       'lectures': lectures, 'total': total})
    return output


def _write_csv(path, rows, fields):
    with Path(path).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json_dumps(value) if isinstance(value, (dict, list)) else value
                             for key, value in row.items()})


def aggregate(config_path, scored_path, out, *, root=None):
    config_path, scored_path, out = [resolve_path(path, root) for path in (config_path, scored_path, out)]
    config = json.loads(config_path.read_text(encoding='utf-8'))
    rows = read_jsonl(scored_path, ScoredItem)
    if len({row.item_id for row in rows}) != len(rows):
        raise ValueError('scored.jsonl contains duplicate item_id values')
    lectures = lecture_table(rows)
    systems = system_table(lectures, seed=config['seed'])
    options = {'target': config['target'], 'baselines': config['baselines'], 'seed': config['seed']}
    compared = comparisons(lectures, **options)
    wtl = win_tie_loss(rows, **options)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / 'lecture_table.jsonl', lectures)
    write_jsonl(out / 'system_table.jsonl', systems)
    lecture_fields = ['system', 'lecture_id', *COUNTS[:6], *METRICS, 'bloom_counts', *COUNTS[6:]]
    system_fields = ['system', 'n_lectures_present', 'n_lectures_scored', *COUNTS,
                     *[field for metric in METRICS for field in (metric, f'{metric}_ci')], 'bloom_counts', 'complete']
    _write_csv(out / 'lecture_table.csv', lectures, lecture_fields)
    _write_csv(out / 'system_table.csv', systems, system_fields)
    write_json(out / 'comparisons.json', compared)
    write_json(out / 'wtl.json', wtl)
    summary = 'System table\n' + '\n'.join(json_dumps(row) for row in systems)
    summary += '\n\nComparisons\n' + '\n'.join(json_dumps(row) for row in compared) + '\n'
    (out / 'summary.md').write_text(summary, encoding='utf-8')
    return {'lecture_table': lectures, 'system_table': systems, 'comparisons': compared, 'wtl': wtl}
