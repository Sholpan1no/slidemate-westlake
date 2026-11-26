"""Merge the shard files of a run, compute its metrics, and summarise its model calls."""
import json
from datetime import datetime, timezone
from pathlib import Path

from slidemate.core.ingest import read_jsonl

from . import metrics as metrics_module
from .judge_sanity import judge_sanity_metrics
from .config import ExperimentConfig
from .evalset import load_lectures

def merge(run_dir, *, config=None, lectures=None):
    """Concatenate shard files, compute metrics for the pipeline, and write metrics.json + manifest.json."""
    run_dir = Path(run_dir)
    if config is None:
        config = ExperimentConfig.from_dict(json.loads((run_dir / 'config.resolved.json').read_text(encoding='utf-8')), base_dir=str(run_dir))
    rows = []
    for name in ('items', 'calls'):
        parts = sorted(run_dir.glob(f'{name}.*.jsonl'))
        merged = run_dir / f'{name}.jsonl'
        with merged.open('w', encoding='utf-8') as out:
            for part in parts:
                if part == merged:
                    continue
                out.write(part.read_text(encoding='utf-8'))
        if name == 'items':
            rows = list(read_jsonl(merged))
    manifests = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(run_dir.glob('manifest.*.json'))]
    if lectures is None and (config.lectures or config.decks):
        try:
            lectures = load_lectures([str(config.resolve_path(p)) for p in (*config.lectures, *config.decks)])
        except FileNotFoundError:
            lectures = []
    metrics = compute_metrics(rows, config, lectures or [], run_dir=run_dir)
    calls = list(read_jsonl(run_dir / 'calls.jsonl')) if (run_dir / 'calls.jsonl').is_file() else []
    metrics['calls'] = summarize_calls(calls, config.pricing)
    (run_dir / 'metrics.json').write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    combined = dict(manifests[0]) if manifests else {'experiment': config.name, 'run_id': run_dir.name}
    # ``all([])`` is true: require at least one shard before calling a merged
    # run complete.  This prevents an empty/misconfigured run from becoming a
    # false successful experiment with zero candidates and zero calls.
    combined.update({'status': 'complete' if manifests and all(m.get('status') == 'complete' for m in manifests) else 'partial',
                     'shards': [m.get('shard') for m in manifests], 'items_total': len(rows),
                     'items_failed': sum(1 for r in rows if r.get('status') == 'error'),
                     'counts': unit_counts(run_dir),
                     'usage': metrics['calls'].get('usage'), 'cost_usd_estimate': metrics['calls'].get('cost_usd_estimate'),
                     'latency_ms': metrics['calls'].get('latency_ms'), 'merged_at': datetime.now(timezone.utc).isoformat()})
    (run_dir / 'manifest.json').write_text(json.dumps(combined, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return metrics


def unit_counts(run_dir):
    """Completed and failed units across every shard's resume log (robust to resumed runs)."""
    done = failed = 0
    for path in sorted(Path(run_dir).glob('units.*.jsonl')):
        for row in read_jsonl(path):
            if row.get('error'):
                failed += 1
            else:
                done += 1
    return {'done': done, 'failed': failed}


def summarize_calls(calls, pricing):
    prompt = sum(c.get('usage', {}).get('prompt_tokens') or 0 for c in calls if c.get('usage'))
    completion = sum(c.get('usage', {}).get('completion_tokens') or 0 for c in calls if c.get('usage'))
    latencies = sorted(c.get('latency_ms') or 0 for c in calls if c.get('status') == 'ok' and not c.get('cached'))
    def pct(q):
        if not latencies:
            return None
        return latencies[min(len(latencies) - 1, int(round(q * (len(latencies) - 1))))]
    cost = prompt / 1000 * float(pricing.get('prompt_per_1k', 0) or 0) + completion / 1000 * float(pricing.get('completion_per_1k', 0) or 0)
    by_tag = {}
    for c in calls:
        by_tag.setdefault(c.get('tag'), {'calls': 0, 'errors': 0, 'cached': 0})
        by_tag[c['tag']]['calls'] += 1
        by_tag[c['tag']]['errors'] += c.get('status') == 'error'
        by_tag[c['tag']]['cached'] += bool(c.get('cached'))
    return {'calls': len(calls), 'cached': sum(1 for c in calls if c.get('cached')), 'errors': sum(1 for c in calls if c.get('status') == 'error'),
            'usage': {'prompt_tokens': prompt, 'completion_tokens': completion}, 'cost_usd_estimate': round(cost, 4),
            'latency_ms': {'p50': pct(0.5), 'p95': pct(0.95)}, 'by_tag': by_tag}


def apply_judgments(rows, judgment_rows):
    """Join judgment rows back onto the authoring rows they judged (returns new dicts)."""
    by_target = {j['target_item_id']: j['judgments'] for j in judgment_rows if j.get('kind') == 'judgment' and j.get('target_item_id') and isinstance(j.get('judgments'), dict)}
    out = []
    for row in rows:
        if row.get('item_id') in by_target:
            row = {**row, 'judgments': {**row.get('judgments', {}), **by_target[row['item_id']]}}
        out.append(row)
    return out


def compute_metrics(rows, config, lectures, *, run_dir=None):
    pipeline = config.pipeline
    instructor_by_deck = {l.id: l.instructor for l in lectures if l.instructor}
    summary = {'pipeline': pipeline, 'rows': len(rows), 'errors': sum(1 for r in rows if r.get('status') == 'error')}
    if pipeline in ('authoring', 'baseline_authoring'):
        summary['authoring'] = metrics_module.authoring_metrics([r for r in rows if r.get('kind') == 'authoring'], instructor_by_deck=instructor_by_deck)
    elif pipeline in ('simulate', 'baseline_tutoring'):
        sim_rows = [r for r in rows if r.get('kind') == 'simulate' and r.get('status') == 'ok']
        summary['simulate'] = metrics_module.simulate_metrics(sim_rows)
        summary['simulator_checks'] = metrics_module.simulator_checks(sim_rows) if sim_rows else None
    elif pipeline == 'practice':
        summary['assessor_vs_human'] = metrics_module.assessor_vs_human([r for r in rows if r.get('kind') == 'practice'])
    elif pipeline == 'judge':
        judged = []
        if config.input and run_dir is not None:
            source = config.resolve_path(config.input)
            source = source / 'items.jsonl' if source.is_dir() else source
            judged = apply_judgments([r for r in read_jsonl(source) if r.get('task')], rows)
            with (run_dir / 'items.judged.jsonl').open('w', encoding='utf-8') as out:
                for r in judged:
                    out.write(json.dumps(r, ensure_ascii=False) + '\n')
        summary['authoring'] = metrics_module.authoring_metrics(judged, instructor_by_deck=instructor_by_deck) if judged else None
        summary['judge_agreement'] = metrics_module.judge_agreement(rows)
    elif pipeline == 'judge_sanity':
        summary['judge_sanity'] = judge_sanity_metrics([r for r in rows if r.get('kind') == 'judge_sanity'])
    elif pipeline == 'assessment_agreement':
        summary['assessment_agreement'] = next((r['metrics'] for r in rows if r.get('kind') == 'assessment_agreement'), None)
    elif pipeline == 'judge_calibration':
        summary['calibration'] = next((r.get('rows') for r in rows if r.get('kind') == 'judge_calibration'), None)
        summary['preference'] = next((r.get('preference') for r in rows if r.get('kind') == 'judge_calibration'), None)
    return summary
