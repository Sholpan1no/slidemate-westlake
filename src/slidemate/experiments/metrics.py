"""Table 1 metrics, simulator checks and judge/assessor agreement, computed from JSONL rows (schemas.py).

Inputs are lists of plain dicts as loaded from items.jsonl (tuples are lists, enums are strings), so
every number here can be recomputed without the code that produced the rows. Averages are reported
per condition and overall; confidence intervals are cluster bootstraps over lectures (`deck_id`).
Return values are JSON-serialisable, with None wherever a quantity is undefined.
"""
from collections import Counter
from collections.abc import Mapping

from slidemate.core.labels import DATASET_LABELS, parse_label, to_dataset_label
from slidemate.core.types import APPLY_OR_ABOVE, BLOOM_LEVELS

from .judge import RATING_CRITERIA, keyword_matches
from .stats import cluster_bootstrap_ci, cohen_kappa, krippendorff_alpha, macro_f1, mann_whitney_u, mean, ppi_mean, spearman_rho, vargha_delaney_a12

LABELS = DATASET_LABELS
ASSESSOR_LABELS = ('misconception', 'partial', 'understood')      # ordered for quadratic-weighted kappa
GAIN_KINDS = ('retention', 'transfer')
SEEDING_THRESHOLD = 0.8


# --------------------------------------------------------------------------- shared helpers

from .schemas import row_get as _get


def _path(row, path):
    """Value at a dotted path inside nested dicts (None when any step is missing)."""
    if callable(path):
        return path(row)
    value = row
    for step in path.split('.'):
        if not isinstance(value, Mapping) or step not in value:
            return None
        value = value[step]
    return value


def _group(rows, key):
    groups = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return groups


def _share(count, total):
    return count / total if total else None


def _rate(flags):
    flags = list(flags)
    return _share(sum(1 for f in flags if f), len(flags))


def _ok(row):
    return row.get('status', 'ok') == 'ok'


def _valid(row):
    return _ok(row) and row.get('task') is not None


def _judgments(row):
    return row.get('judgments') or {}


def _ci(clusters, statistic, n_boot, seed):
    return cluster_bootstrap_ci(clusters, statistic, n_boot=n_boot, seed=seed)


def _instructor_concepts(instructor):
    """[(id, title)] of an InstructorData (or an instructor.json-like dict)."""
    return [(str(_get(c, 'id')), str(_get(c, 'title') or '')) for c in (_get(instructor, 'concepts') or ())]


def _instructor_keywords(instructor):
    keywords = _get(instructor, 'keywords') or {}
    if not keywords:
        keywords = {str(_get(c, 'id')): tuple(_get(c, 'keywords') or ()) for c in (_get(instructor, 'concepts') or ())}
    return {k: tuple(v) for k, v in keywords.items()}


# --------------------------------------------------------------------------- authoring (generation quality)

def _question_text(row):
    task = row.get('task') or {}
    return f"{task.get('question') or ''} {task.get('reference_answer') or ''}"


def _coverage(members, instructor, field):
    """Share of instructor concepts matched by >= 1 question in one (deck, condition, repeat) group."""
    if instructor is None:
        return None
    ids = [cid for cid, _ in _instructor_concepts(instructor)]
    if not ids:
        return None
    keywords = _instructor_keywords(instructor) if field == 'keyword_concepts' else {}
    matched, judged = set(), False
    for row in members:
        judgments = _judgments(row)
        if field in judgments:
            found = judgments[field] or []
        elif keywords:
            found = keyword_matches(_question_text(row), keywords)
        else:
            continue
        judged = True
        matched.update(cid for cid in found if cid in ids)
    return _share(len(matched), len(ids)) if judged else None


def _catalog_entries(members):
    """{catalog concept id: title or None} from catalog_concept_ids (strings or dicts) and row['catalog']."""
    catalog = {}
    for row in members:
        for entry in row.get('catalog_concept_ids') or []:
            if isinstance(entry, Mapping):
                catalog.setdefault(str(entry.get('id')), entry.get('title'))
            else:
                catalog.setdefault(str(entry), None)
        for concept in (row.get('catalog') or {}).get('concepts') or []:
            if isinstance(concept, Mapping) and str(concept.get('id')) in catalog and concept.get('title'):
                catalog[str(concept['id'])] = concept['title']
    return catalog


def _catalog_quality(members, instructor):
    """(recall, precision) of the Curator's catalog against the instructor's list for one group."""
    if instructor is None:
        return None, None
    titles = dict(_instructor_concepts(instructor))
    catalog = _catalog_entries(members)
    if not titles or not catalog:
        return None, None
    matches, judged = {}, False
    for row in members:
        stored = _judgments(row).get('catalog_matches')
        if not isinstance(stored, Mapping):
            continue
        judged = True
        for cat_id, inst_ids in stored.items():
            matches.setdefault(str(cat_id), set()).update(i for i in (inst_ids or []) if i in titles)
    if not judged:
        if not any(catalog.values()):
            return None, None
        keywords = _instructor_keywords(instructor)
        phrases = {cid: (title, *keywords.get(cid, ())) for cid, title in titles.items()}
        for cat_id, title in catalog.items():
            if not title:
                continue
            found = set(keyword_matches(title, phrases))
            found.update(cid for cid, inst_title in titles.items() if inst_title and keyword_matches(inst_title, {cat_id: (title,)}))
            matches[cat_id] = found
    covered = set().union(*matches.values()) if matches else set()
    recall = _share(len(covered & set(titles)), len(titles))
    precision = _share(sum(1 for cat_id in catalog if matches.get(cat_id)), len(catalog))
    return recall, precision


def _bloom(row):
    level = _judgments(row).get('bloom') or (row.get('task') or {}).get('bloom')
    return level if level in BLOOM_LEVELS else None


def _claim_counts(row):
    return Counter(c.get('label') for c in (_judgments(row).get('claims') or []) if isinstance(c, Mapping))


def _pairwise_outcomes(row):
    """'win' | 'loss' | 'tie' per pairwise judgment of the row (the row's own side defaults to 'a')."""
    entries = _judgments(row).get('pairwise')
    entries = entries if isinstance(entries, list) else [entries] if entries else []
    outcomes = []
    for entry in entries:
        if not isinstance(entry, Mapping) or entry.get('preferred') not in ('a', 'b', 'tie'):
            continue
        preferred, side = entry['preferred'], entry.get('side', 'a')
        outcomes.append(('tie' if preferred == 'tie' else 'win' if preferred == side else 'loss', entry.get('opponent')))
    return outcomes


def _authoring_block(rows, instructor_by_deck, n_boot, seed):
    valid = [r for r in rows if _valid(r)]
    groups = _group(valid, lambda r: (r.get('deck_id'), r.get('condition'), r.get('repeat')))
    per_group = {'coverage': {}, 'coverage_keyword': {}, 'catalog_recall': {}, 'catalog_precision': {}}
    for key, members in groups.items():
        instructor = instructor_by_deck.get(key[0])
        per_group['coverage'][key] = _coverage(members, instructor, 'concepts')
        per_group['coverage_keyword'][key] = _coverage(members, instructor, 'keyword_concepts')
        per_group['catalog_recall'][key], per_group['catalog_precision'][key] = _catalog_quality(members, instructor)
    block = {name: mean(v for v in values.values() if v is not None) for name, values in per_group.items()}

    claims = Counter()
    claim_pairs = {}
    for row in valid:
        counts = _claim_counts(row)
        claims.update(counts)
        total = sum(counts.values())
        if total:
            claim_pairs.setdefault(row.get('deck_id'), []).append((counts['supported'], total))
    n_claims = sum(claims.values())
    beyond = claims['beyond_correct'] + claims['beyond_incorrect']
    block.update(support_rate=_share(claims['supported'], n_claims), contradiction_rate=_share(claims['contradicting'], n_claims),
                 beyond_rate=_share(beyond, n_claims), beyond_accuracy=_share(claims['beyond_correct'], beyond), claims=n_claims)

    levels = [(r.get('deck_id'), _bloom(r)) for r in valid]
    levels = [(deck, level) for deck, level in levels if level is not None]
    distribution = Counter(level for _, level in levels)
    block['apply_or_above'] = _rate(level in APPLY_OR_ABOVE for _, level in levels)
    block['bloom_distribution'] = {level: _share(distribution[level], len(levels)) for level in BLOOM_LEVELS} if levels else None

    ratings = [{k: v for k, v in _judgments(r)['rating'].items() if k in RATING_CRITERIA}
               for r in valid if isinstance(_judgments(r).get('rating'), Mapping)]
    ratings = [r for r in ratings if r]
    block['rating_by_criterion'] = {name: mean(r[name] for r in ratings if name in r) for name in RATING_CRITERIA}
    block['rating_mean'] = mean(mean(r.values()) for r in ratings)

    outcomes = [o for r in valid for o in _pairwise_outcomes(r)]
    tally = Counter(outcome for outcome, _ in outcomes)
    block.update(win_rate=_share(tally['win'], tally['win'] + tally['loss']), tie_rate=_share(tally['tie'], len(outcomes)),
                 pairwise={'wins': tally['win'], 'losses': tally['loss'], 'ties': tally['tie'],
                           'opponents': sorted({str(o) for _, o in outcomes if o})})

    block['pairwise']['by_opponent'] = {}
    for opponent in block['pairwise']['opponents']:
        counts = Counter(outcome for outcome, name in outcomes if name == opponent)
        block['pairwise']['by_opponent'][opponent] = {
            'wins': counts['win'], 'losses': counts['loss'], 'ties': counts['tie'],
            'win_rate': _share(counts['win'], counts['win'] + counts['loss']),
            'tie_rate': _share(counts['tie'], sum(counts.values()))}

    block['flagged_rate'] = _rate(r.get('item_status') == 'flagged' or (r.get('task') or {}).get('flagged') for r in valid)
    block['invalid_rate'] = _share(len(rows) - len(valid), len(rows))
    block['mean_rounds'] = mean(r['rounds'] for r in valid if isinstance(r.get('rounds'), (int, float)))
    block.update(questions=len(valid), rows=len(rows), decks=len({r.get('deck_id') for r in valid}),
                 repeats=len({r.get('repeat') for r in valid}))

    coverage_clusters = _group([(k[0], v) for k, v in per_group['coverage'].items() if v is not None], lambda kv: kv[0])
    level_clusters = _group(levels, lambda dl: dl[0])
    block['ci'] = {
        'coverage': _ci({d: [v for _, v in vs] for d, vs in coverage_clusters.items()}, mean, n_boot, seed),
        'apply_or_above': _ci({d: [float(l in APPLY_OR_ABOVE) for _, l in ls] for d, ls in level_clusters.items()}, mean, n_boot, seed),
        'support_rate': _ci(claim_pairs, _pooled_share, n_boot, seed),
    }
    return block


def _pooled_share(pairs):
    """Pooled share from (count, total) pairs; the bootstrap statistic behind the claim rates."""
    total = sum(t for _, t in pairs)
    return _share(sum(c for c, _ in pairs), total)


KIND_COLUMNS = ('questions', 'apply_or_above', 'rating_mean', 'rating_by_criterion', 'support_rate', 'contradiction_rate', 'flagged_rate', 'mean_rounds', 'bloom_distribution')


def _task_kind(row):
    task = row.get('task') or {}
    return task.get('kind') if isinstance(task, dict) else None


def authoring_by_kind(rows, instructor_by_deck):
    """Generation quality per question kind (explain, apply, counterexample, contrast, diagnose, mcq, open)."""
    out = {}
    for kind, subset in sorted(_group([r for r in rows if _task_kind(r)], _task_kind).items()):
        block = _authoring_block(subset, instructor_by_deck, 0, 0)
        out[kind] = {column: block.get(column) for column in KIND_COLUMNS}
    return out


def authoring_metrics(rows, *, instructor_by_deck, n_boot=1000, seed=0):
    """Generation-quality columns of Table 1 per condition and overall, from authoring rows with judgments."""
    rows = list(rows)
    conditions = {}
    for condition, subset in _group(rows, lambda r: r.get('condition')).items():
        conditions[condition] = _authoring_block(subset, instructor_by_deck, n_boot, seed)
        conditions[condition]['by_kind'] = authoring_by_kind(subset, instructor_by_deck)
    overall = _authoring_block(rows, instructor_by_deck, n_boot, seed)
    overall['by_kind'] = authoring_by_kind(rows, instructor_by_deck)
    return {'conditions': conditions, 'overall': overall, 'rows': len(rows)}


# --------------------------------------------------------------------------- simulated students

def _gain_clusters(rows, kind):
    clusters = {}
    for row in rows:
        value = (row.get('gains') or {}).get(kind)
        if value is not None:
            clusters.setdefault(row.get('deck_id'), []).append(float(value))
    return clusters


def _detection_pairs(rows):
    pairs = []
    for row in rows:
        seeded, detection = row.get('seeded_misconception'), row.get('detection') or {}
        if seeded and 'detected_misconception' in detection:
            pairs.append((seeded, detection['detected_misconception']))
    return pairs


def _simulate_block(rows, n_boot, seed):
    ok = [r for r in rows if _ok(r)]
    clusters = {kind: _gain_clusters(ok, kind) for kind in GAIN_KINDS}
    block = {'g_ret': mean(v for vs in clusters['retention'].values() for v in vs),
             'g_tr': mean(v for vs in clusters['transfer'].values() for v in vs)}
    pairs = _detection_pairs(ok)
    detection = macro_f1([t for t, _ in pairs], [p for _, p in pairs]) if pairs else None
    block['detection_macro_f1'] = detection['macro_f1'] if detection else None
    block['detection'] = {'n': len(pairs), 'per_label': detection['per_label'] if detection else None}
    leaks = [bool(flag) for r in ok for flag in ((r.get('detection') or {}).get('hint_leaks') or [])]
    block.update(leakage_rate=_rate(leaks), hints_judged=len(leaks))
    seeded = [r for r in ok if r.get('seeded_misconception')]
    expressed = [(r.get('detection') or {}).get('first_answer_expresses_misconception') for r in seeded]
    expressed = [e for e in expressed if e is not None]
    block.update(seeding_rate=_rate(expressed), seeded=len(seeded), seeding_judged=len(expressed))
    tasks = [t for r in ok for t in ((r.get('session') or {}).get('tasks') or []) if isinstance(t, Mapping)]
    block.update(attempts_mean=mean(len(t.get('attempts') or []) for t in tasks),
                 hints_mean=mean(float(t.get('hints_used') or 0) for t in tasks),
                 exposed_rate=_rate(t.get('exposed') for t in tasks),
                 students=len(ok), rows=len(rows), invalid_rate=_share(len(rows) - len(ok), len(rows)),
                 decks=len({r.get('deck_id') for r in ok}), repeats=len({r.get('repeat') for r in ok}))
    block['ci'] = {'g_ret': _ci(clusters['retention'], mean, n_boot, seed), 'g_tr': _ci(clusters['transfer'], mean, n_boot, seed)}
    return block


def simulate_by_kind(rows):
    """Practice outcomes per question kind from the session task records (attempts, exposure, final labels)."""
    tasks = [t for r in rows if _ok(r) for t in ((r.get('session') or {}).get('tasks') or []) if t.get('kind')]
    out = {}
    for kind, subset in sorted(_group(tasks, lambda t: t['kind']).items()):
        labels = Counter(t.get('final_label') for t in subset if t.get('final_label'))
        detected = sum(1 for t in subset for a in t.get('attempts', []) if a.get('misconception_id'))
        out[kind] = {'tasks': len(subset), 'attempts_mean': mean(len(t.get('attempts', [])) for t in subset),
                     'hints_mean': mean(t.get('hints_used', 0) for t in subset), 'exposed_rate': _rate(t.get('exposed') for t in subset),
                     'understood_rate': _share(labels.get('understood', 0), sum(labels.values())),
                     'misconception_named_rate': _share(detected, sum(len(t.get('attempts', [])) for t in subset)),
                     'final_labels': dict(labels)}
    return out


def simulate_metrics(rows, *, n_boot=1000, seed=0):
    """Tutoring columns of Table 1 (gains, detection, leakage) plus seeding and session statistics, per condition."""
    rows = list(rows)
    conditions = {}
    for condition, subset in _group(rows, lambda r: r.get('condition')).items():
        conditions[condition] = _simulate_block(subset, n_boot, seed)
        conditions[condition]['by_kind'] = simulate_by_kind(subset)
    overall = _simulate_block(rows, n_boot, seed)
    overall['by_kind'] = simulate_by_kind(rows)
    return {'conditions': conditions, 'overall': overall, 'rows': len(rows)}


def compare_conditions(rows, metric_path, a, b):
    """Mann-Whitney U and A12 of condition `a` over `b` on per-repeat means of the metric at `metric_path`."""
    per_repeat = {}
    for row in rows:
        condition = row.get('condition')
        if condition not in (a, b) or not _ok(row):
            continue
        value = _path(row, metric_path)
        if value is not None:
            per_repeat.setdefault((condition, row.get('repeat')), []).append(float(value))
    values = {}
    for condition in (a, b):
        keys = sorted((k for k in per_repeat if k[0] == condition), key=lambda k: (str(type(k[1])), k[1]))
        values[condition] = [mean(per_repeat[k]) for k in keys]
    x, y = values[a], values[b]
    test = mann_whitney_u(x, y)
    return {'metric': metric_path if isinstance(metric_path, str) else getattr(metric_path, '__name__', 'metric'),
            'a': a, 'b': b, 'values_a': x, 'values_b': y, 'mean_a': mean(x), 'mean_b': mean(y), 'n_a': len(x), 'n_b': len(y),
            'mann_whitney': test, 'p_two_sided': test['p_two_sided'], 'a12': vargha_delaney_a12(x, y)}


def human_correlation(rows, human_gains, *, system='full', baseline=None, gain='transfer'):
    """Spearman's rho between simulated per-concept gains (of `system`, minus `baseline` when given) and human gains."""
    def per_concept(condition):
        values = {}
        for row in rows:
            if row.get('condition') != condition or not _ok(row):
                continue
            g = row.get('gains') or {}
            kinds = GAIN_KINDS if gain is None else (gain,)
            value = mean(g[k] for k in kinds if g.get(k) is not None)
            if value is not None:
                values.setdefault(row.get('concept_id'), []).append(value)
        return {cid: mean(vs) for cid, vs in values.items()}

    simulated = per_concept(system)
    if baseline is not None:
        reference = per_concept(baseline)
        simulated = {cid: v - reference[cid] for cid, v in simulated.items() if cid in reference}
    concepts = [cid for cid in simulated if cid in human_gains and human_gains[cid] is not None]
    rho = spearman_rho([simulated[c] for c in concepts], [float(human_gains[c]) for c in concepts]) if len(concepts) >= 2 else None
    return {'rho': rho, 'n': len(concepts), 'concepts': concepts, 'simulated': {c: simulated[c] for c in concepts},
            'human': {c: float(human_gains[c]) for c in concepts}, 'passes': None if rho is None else rho > 0}


def simulator_checks(rows, *, controls=('uninformative', 'mismatched'), system='full', seeding_threshold=SEEDING_THRESHOLD,
                     human_gains=None):
    """The three simulator checks of Section 4.3: gains above both controls, seeding >= 0.8, human correlation."""
    rows = list(rows)
    conditions = simulate_metrics(rows, n_boot=0)['conditions']
    system_gains = {k: (conditions.get(system) or {}).get(k) for k in ('g_ret', 'g_tr')}
    control_gains = {name: {k: (conditions.get(name) or {}).get(k) for k in ('g_ret', 'g_tr')} for name in controls}
    by_gain = {}
    for key, kind in (('g_ret', 'retention'), ('g_tr', 'transfer')):
        own = system_gains[key]
        others = [control_gains[name][key] for name in controls]
        by_gain[kind] = None if own is None or any(o is None for o in others) or not controls else all(own > o for o in others)
    gains_check = {'passes': None if any(v is None for v in by_gain.values()) else all(by_gain.values()),
                   'by_gain': by_gain, 'system': system, 'system_gains': system_gains, 'controls': control_gains}
    seeded = [r for r in rows if _ok(r) and r.get('seeded_misconception')]
    expressed = [(r.get('detection') or {}).get('first_answer_expresses_misconception') for r in seeded]
    expressed = [e for e in expressed if e is not None]
    rate = _rate(expressed)
    seeding = {'passes': None if rate is None else rate >= seeding_threshold, 'value': rate, 'threshold': seeding_threshold,
               'seeded': len(seeded), 'judged': len(expressed)}
    correlation = human_correlation(rows, human_gains, system=system) if human_gains is not None else None
    flags = [gains_check['passes'], seeding['passes']] + ([correlation['passes']] if correlation else [])
    return {'passes': None if any(f is None for f in flags) else all(flags), 'gains_exceed_controls': gains_check,
            'seeding': seeding, 'human_correlation': correlation}


# --------------------------------------------------------------------------- assessment agreement (moved from research.py)


def agreement(left, right):
    """Observed agreement and unweighted Cohen's kappa of two equally long label lists (research.py keys)."""
    result = cohen_kappa(left, right)
    return {'n': result['n'], 'agreement': result['observed'], 'kappa': result['kappa']}


def assessment_agreement(records):
    """Annotator agreement, model agreement on non-abstained rows, abstentions, false-understood and the confusion matrix."""
    records = list(records)
    labels = [{key: to_dataset_label(value) for key, value in r['labels'].items()} for r in records]
    available = [r for r in labels if r.get('model') is not None]
    scored = [r for r in available if r['model'] in LABELS]
    confusion = {actual: {predicted: 0 for predicted in LABELS} for actual in LABELS}
    for r in scored:
        confusion[r['adjudicated']][r['model']] += 1
    negative = [r for r in scored if r['adjudicated'] != 'understood']
    return {'records': len(records), 'synthetic_records': sum(bool(r.get('provenance', {}).get('synthetic')) for r in records),
            'human_agreement': agreement([r['annotator_a'] for r in labels], [r['annotator_b'] for r in labels]),
            'model_agreement_on_nonabstained': agreement([r['adjudicated'] for r in scored], [r['model'] for r in scored]),
            'prediction_coverage': len(available) / len(records) if records else None,
            'nonabstained_coverage': len(scored) / len(records) if records else None,
            'abstentions': sum(r['model'] == 'uncertain' for r in available),
            'false_understood': {'count': sum(r['model'] == 'understood' for r in negative), 'denominator': len(negative)},
            'confusion': confusion}




# --------------------------------------------------------------------------- assessor vs human (practice rows)

def _assessor_block(pairs):
    """pairs: [(adjudicated, model)] in canonical spellings; uncertain/nonattempt model labels are abstentions."""
    scored = [(h, m) for h, m in pairs if m in ASSESSOR_LABELS]
    human, model = [h for h, _ in scored], [m for _, m in scored]
    weighted = cohen_kappa(human, model, weights='quadratic', labels=ASSESSOR_LABELS)
    plain = cohen_kappa(human, model, labels=ASSESSOR_LABELS)
    confusion = {actual: {predicted: 0 for predicted in ASSESSOR_LABELS} for actual in ASSESSOR_LABELS}
    for h, m in scored:
        confusion[h][m] += 1
    negative = [m for h, m in scored if h == 'misconception']
    false_understood = sum(1 for m in negative if m == 'understood')
    return {'n': len(pairs), 'scored': len(scored), 'abstentions': sum(1 for _, m in pairs if m == 'uncertain'),
            'kappa_w': weighted['kappa'], 'kappa': plain['kappa'], 'agreement': plain['observed'],
            'false_understood': {'count': false_understood, 'denominator': len(negative), 'rate': _share(false_understood, len(negative))},
            'confusion': confusion}


def assessor_vs_human(practice_rows):
    """Quadratic-weighted kappa of Assessor labels against adjudicated human labels, overall and per language."""
    pairs, unlabelled = [], 0
    for row in practice_rows:
        adjudicated = (row.get('human_labels') or {}).get('adjudicated')
        model = (row.get('assessment') or {}).get('label')
        if adjudicated is None or model is None:
            unlabelled += 1
            continue
        pairs.append((row.get('language'), parse_label(adjudicated).value, parse_label(model).value))
    result = _assessor_block([(h, m) for _, h, m in pairs])
    result['unlabelled'] = unlabelled
    result['labels'] = list(ASSESSOR_LABELS)
    result['by_language'] = {language: _assessor_block([(h, m) for l, h, m in pairs if l == language])
                             for language in sorted({l for l, _, _ in pairs}, key=str)}
    return result


# --------------------------------------------------------------------------- judge correction and tables

def judge_agreement(judgment_rows):
    """Agreement between the first and second judge on rows that carry both judgment sets."""
    pairs = [(r['judgments'], r['judgments_second']) for r in judgment_rows if r.get('kind') == 'judgment' and r.get('judgments_second')]
    if not pairs:
        return None
    bloom = [(a.get('bloom'), b.get('bloom')) for a, b in pairs if a.get('bloom') and b.get('bloom')]
    concepts = [(sorted(a.get('concepts') or []), sorted(b.get('concepts') or [])) for a, b in pairs if 'concepts' in a and 'concepts' in b]
    ratings = {criterion: [[a['rating'][criterion], b['rating'][criterion]] for a, b in pairs
                           if isinstance(a.get('rating'), dict) and isinstance(b.get('rating'), dict)
                           and criterion in a['rating'] and criterion in b['rating']] for criterion in RATING_CRITERIA}
    pairwise = [(a['pairwise'].get('preferred'), b['pairwise'].get('preferred')) for a, b in pairs
                if isinstance(a.get('pairwise'), dict) and isinstance(b.get('pairwise'), dict)]
    by_opponent = {}
    for a, b in pairs:
        def entries(judgments):
            value = judgments.get('pairwise') or []
            return value if isinstance(value, list) else [value]
        first = {e['opponent']: e['preferred'] for e in entries(a) if e.get('opponent')}
        second = {e['opponent']: e['preferred'] for e in entries(b) if e.get('opponent')}
        for opponent in first.keys() & second.keys():
            by_opponent.setdefault(opponent, []).append((first[opponent], second[opponent]))
    support = [(_support_rate(a.get('claims')), _support_rate(b.get('claims'))) for a, b in pairs if a.get('claims') and b.get('claims')]
    out = {'pairs': len(pairs)}
    out['bloom'] = cohen_kappa([x for x, _ in bloom], [y for _, y in bloom]) if bloom else None
    out['concepts_exact'] = _rate(x == y for x, y in concepts) if concepts else None
    out['rating_alpha'] = {criterion: krippendorff_alpha(units, level='interval') if len(units) >= 2 else None for criterion, units in ratings.items()}
    out['pairwise'] = cohen_kappa([x for x, _ in pairwise], [y for _, y in pairwise]) if pairwise else None
    out['pairwise_by_opponent'] = {name: cohen_kappa([a for a, _ in values], [b for _, b in values], labels=('a', 'b', 'tie'))
                                   for name, values in by_opponent.items()}
    out['support_rate_gap'] = mean(abs(x - y) for x, y in support if x is not None and y is not None) if support else None
    return out


def _support_rate(claims):
    labels = [c.get('label') for c in claims or [] if isinstance(c, dict)]
    return _share(sum(1 for l in labels if l == 'supported'), len(labels)) if labels else None


def ppi_corrected(judge_all, judge_labeled, human_labeled, *, alpha=0.05):
    """Prediction-powered estimate of a judged metric from judge scores on all items and the annotated sample."""
    return ppi_mean(judge_all, judge_labeled, human_labeled, alpha=alpha)


def metric_table(metrics_by_condition, columns, *, digits=None):
    """One row per condition with the requested columns (dotted paths into that condition's metrics)."""
    table = []
    for condition, metrics in metrics_by_condition.items():
        row = {'condition': condition}
        for column in columns:
            label, path = column if isinstance(column, (tuple, list)) else (column, column)
            value = _path(metrics, path)
            if digits is not None and isinstance(value, float):
                value = round(value, digits)
            row[label] = value
        table.append(row)
    return table


__all__ = ['authoring_metrics', 'simulate_metrics', 'compare_conditions', 'simulator_checks', 'human_correlation',
           'authoring_by_kind', 'simulate_by_kind', 'judge_agreement', 'assessment_agreement', 'agreement', 'assessor_vs_human', 'ppi_corrected', 'metric_table',
           'LABELS', 'ASSESSOR_LABELS', 'GAIN_KINDS', 'SEEDING_THRESHOLD']
