"""Human-readable summaries of a run: Markdown tables shaped like Table 1 of the paper."""
import json
from pathlib import Path


def _fmt(value, pct=False, digits=2):
    if value is None:
        return '--'
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, int):
        return f'{100 * value:.1f}' if pct else str(value)
    if isinstance(value, float):
        return f'{100 * value:.1f}' if pct else f'{value:.{digits}f}'
    return str(value)


def _ci(block, key):
    ci = (block or {}).get('ci', {}).get(key)
    if not ci or ci.get('low') is None:
        return ''
    return f' [{_fmt(ci["low"], pct=True)}, {_fmt(ci["high"], pct=True)}]'


AUTHORING_COLUMNS = (('coverage', 'Cov.', True), ('support_rate', 'Sup.', True), ('contradiction_rate', 'Con.', True),
                     ('apply_or_above', 'App.+', True), ('rating_mean', 'Rating', False), ('win_rate', 'Win', True),
                     ('flagged_rate', 'Flagged', True), ('questions', 'N', False))
SIMULATE_COLUMNS = (('detection_macro_f1', 'Det.', False), ('leakage_rate', 'Leak', True), ('g_ret', 'g_ret', False),
                    ('g_tr', 'g_tr', False), ('seeding_rate', 'Seeded', True), ('students', 'N', False))


def markdown_table(per_condition, columns, *, title):
    lines = [f'### {title}', '', '| Condition | ' + ' | '.join(label for _, label, _ in columns) + ' |',
             '|---|' + '---|' * len(columns)]
    for name, block in per_condition.items():
        cells = []
        for key, _, pct in columns:
            value = (block or {}).get(key)
            cells.append(_fmt(value, pct=pct) + (_ci(block, key) if pct and key in ('coverage', 'apply_or_above', 'support_rate') else ''))
        lines.append(f'| {name} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines) + '\n'


KIND_AUTHORING_COLUMNS = (('questions', 'N', False), ('apply_or_above', 'App.+', True), ('rating_mean', 'Rating', False),
                          ('support_rate', 'Sup.', True), ('contradiction_rate', 'Con.', True), ('flagged_rate', 'Flagged', True))
KIND_SIMULATE_COLUMNS = (('tasks', 'N', False), ('attempts_mean', 'Attempts', False), ('hints_mean', 'Hints', False),
                         ('exposed_rate', 'Exposed', True), ('understood_rate', 'Understood', True), ('misconception_named_rate', 'Misc. named', True))


def render(metrics, manifest=None):
    manifest = manifest or {}
    out = [f'# {manifest.get("experiment", metrics.get("pipeline", "run"))} — {manifest.get("run_id", "")}', '']
    out.append(f'Pipeline: `{metrics.get("pipeline")}` · rows: {metrics.get("rows")} · errors: {metrics.get("errors")} · '
               f'status: {manifest.get("status", "?")} · commit: {(manifest.get("git") or {}).get("commit", "")[:10]}'
               f'{" (dirty)" if (manifest.get("git") or {}).get("dirty") else ""}')
    calls = metrics.get('calls') or {}
    if calls:
        out.append(f'Model calls: {calls.get("calls")} ({calls.get("cached")} cached, {calls.get("errors")} errors) · '
                   f'tokens in/out: {calls.get("usage", {}).get("prompt_tokens")}/{calls.get("usage", {}).get("completion_tokens")} · '
                   f'latency p50/p95 ms: {calls.get("latency_ms", {}).get("p50")}/{calls.get("latency_ms", {}).get("p95")} · '
                   f'cost estimate: ${calls.get("cost_usd_estimate", 0)}')
    out.append('')
    authoring = metrics.get('authoring')
    if authoring and authoring.get('conditions'):
        out.append(markdown_table(authoring['conditions'], AUTHORING_COLUMNS, title='Generation quality (per condition)'))
        if (authoring.get('overall') or {}).get('by_kind'):
            out.append(markdown_table(authoring['overall']['by_kind'], KIND_AUTHORING_COLUMNS, title='Generation quality by question kind (all conditions)'))
    simulate = metrics.get('simulate')
    if simulate and simulate.get('conditions'):
        out.append(markdown_table(simulate['conditions'], SIMULATE_COLUMNS, title='Tutoring with simulated students (per condition)'))
        if (simulate.get('overall') or {}).get('by_kind'):
            out.append(markdown_table(simulate['overall']['by_kind'], KIND_SIMULATE_COLUMNS, title='Practice outcomes by question kind (all conditions)'))
        checks = metrics.get('simulator_checks')
        if checks:
            out.append('Simulator checks: ' + ', '.join(f'{k}: {_fmt(v)}' for k, v in checks.items() if not isinstance(v, dict)))
            out.append('')
    sanity = metrics.get('judge_sanity')
    if sanity:
        rows = {name: {'hit_rate': e.get('hit_rate'), 'n': e.get('n'), 'errors': e.get('errors'), 'passes': e.get('passes')} for name, e in sanity['checks'].items()}
        out.append(markdown_table(rows, (('hit_rate', 'Hit rate', True), ('n', 'N', False), ('errors', 'Errors', False), ('passes', 'Passes', False)),
                                  title=f'Judge planted-defect checks (threshold {sanity["threshold"]:.0%}; all pass: {_fmt(sanity["all_pass"])})'))
    inter = metrics.get('judge_agreement')
    if inter:
        out.append('### Inter-judge agreement\n')
        out.append(f'- pairs: {inter.get("pairs")} · Bloom κ: {_fmt((inter.get("bloom") or {}).get("kappa"))} · concept match exact: {_fmt(inter.get("concepts_exact"))} · '
                   f'pairwise κ: {_fmt((inter.get("pairwise") or {}).get("kappa"))} · support-rate gap: {_fmt(inter.get("support_rate_gap"))}')
        for opponent, agreement in (inter.get('pairwise_by_opponent') or {}).items():
            out.append(f'- {opponent} preference κ: {_fmt(agreement.get("kappa"))} (n={agreement.get("n")})')
        alphas = inter.get('rating_alpha') or {}
        out.append('- rating α: ' + ', '.join(f'{k} {_fmt(v)}' for k, v in alphas.items()))
        out.append('')
    agreement = metrics.get('assessment_agreement')
    if agreement:
        human, model = agreement.get('human_agreement', {}), agreement.get('model_agreement_on_nonabstained', {})
        out.append('### Assessment agreement\n')
        out.append(f'- records: {agreement.get("records")} (synthetic: {agreement.get("synthetic_records")})')
        out.append(f'- human κ: {_fmt(human.get("kappa"))} (agreement {_fmt(human.get("agreement"))}, n={human.get("n")})')
        out.append(f'- model κ on non-abstained: {_fmt(model.get("kappa"))} (n={model.get("n")}), abstentions: {agreement.get("abstentions")}')
        fu = agreement.get('false_understood', {})
        out.append(f'- false understood: {fu.get("count")}/{fu.get("denominator")}')
        out.append('')
    assessor = metrics.get('assessor_vs_human')
    if assessor:
        out.append('### Assessor vs adjudicated labels\n')
        out.append('```json\n' + json.dumps(assessor, indent=2, ensure_ascii=False) + '\n```\n')
    return '\n'.join(out)


def load_run(run_dir):
    run_dir = Path(run_dir)
    metrics = json.loads((run_dir / 'metrics.json').read_text(encoding='utf-8')) if (run_dir / 'metrics.json').is_file() else {}
    manifest = json.loads((run_dir / 'manifest.json').read_text(encoding='utf-8')) if (run_dir / 'manifest.json').is_file() else {}
    return metrics, manifest


def compare(run_dirs):
    """One table across runs: each run's per-condition rows, prefixed with the run's experiment name."""
    authoring, simulate = {}, {}
    for run_dir in run_dirs:
        metrics, manifest = load_run(run_dir)
        prefix = manifest.get('experiment') or Path(run_dir).name
        for name, block in ((metrics.get('authoring') or {}).get('conditions') or {}).items():
            authoring[f'{prefix}/{name}'] = block
        for name, block in ((metrics.get('simulate') or {}).get('conditions') or {}).items():
            simulate[f'{prefix}/{name}'] = block
    out = []
    if authoring:
        out.append(markdown_table(authoring, AUTHORING_COLUMNS, title='Generation quality'))
    if simulate:
        out.append(markdown_table(simulate, SIMULATE_COLUMNS, title='Tutoring with simulated students'))
    return '\n'.join(out) or 'No metrics found.\n'


__all__ = ['render', 'compare', 'load_run', 'markdown_table']
