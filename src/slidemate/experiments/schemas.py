"""Row schemas written to results/<experiment>/<run>/items.*.jsonl, shared by runners and metrics.

Every row carries the common keys from `base_row`; pipeline-specific keys are documented per
constructor. Rows are plain dicts so that metrics can be recomputed from JSONL without the code
that produced them.
"""
import time

from slidemate.core.types import to_dict


def row_get(obj, key, default=None):
    """Read a field from a row dict or a dataclass (rows come back from JSONL as dicts)."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def base_row(*, item_id, run_id, pipeline, condition, repeat, seed, deck_id, revision, language, status='ok', error=None):
    return {'item_id': item_id, 'run_id': run_id, 'pipeline': pipeline, 'condition': condition, 'repeat': repeat,
            'seed': seed, 'deck_id': deck_id, 'revision': revision, 'language': language, 'status': status,
            'error': error, 'finished_at': time.time()}


def authoring_row(common, *, concept_id, page, task, verdicts, rounds, item_status, stages, catalog_concept_ids=None, baseline=None):
    """One generated question (or a failed draft).

    judgments (added later by the judge pipeline): {'concepts': [matched instructor concept ids],
    'keyword_concepts': [...], 'bloom': level, 'claims': [{'claim','label'}], 'rating': {criterion: 1-5},
    'pairwise': [{'opponent': name, 'opponent_item_id': id, 'preferred': 'a'|'b'|'tie'}]}
    """
    return {**common, 'kind': 'authoring', 'baseline': baseline, 'concept_id': concept_id, 'page': page,
            'task': to_dict(task) if task is not None else None, 'verdicts': [to_dict(v) for v in verdicts],
            'rounds': rounds, 'item_status': item_status, 'stages': list(stages),
            'catalog_concept_ids': list(catalog_concept_ids) if catalog_concept_ids is not None else None,
            'judgments': {}}


def simulate_row(common, *, concept_id, student_id, persona, seeded_misconception, tutoring, pretest, session, posttest, gains, stages):
    """One simulated student on one concept under one tutoring condition.

    pretest/posttest: {'retention': mean score 0-1 or None, 'transfer': ..., 'items': [{'id','kind','answer','score'}]}
    session: {'tasks': [{'task_id', 'attempts': [{'index','answer','label','misconception_id','response':[turns]}],
              'hints_used', 'exposed', 'gave_up'}], 'turns': [all turns], 'tokens_in_context': int}
    gains: {'retention': g or None, 'transfer': g or None}
    detection (added by the judge pipeline or the Assessor): {'detected_misconception': id|None,
    'first_answer_expresses_misconception': bool|None, 'hint_leaks': [bool per hint]}
    """
    return {**common, 'kind': 'simulate', 'concept_id': concept_id, 'student_id': student_id, 'persona': persona,
            'seeded_misconception': seeded_misconception, 'tutoring': tutoring, 'pretest': pretest, 'session': session,
            'posttest': posttest, 'gains': gains, 'stages': list(stages), 'detection': {}}


def practice_row(common, *, task, answer, assessment, human_labels=None, annotator_language=None, stages=()):
    """One assessed free-text answer (judge calibration of the Assessor on real answers)."""
    return {**common, 'kind': 'practice', 'task': to_dict(task), 'answer': answer, 'assessment': to_dict(assessment),
            'human_labels': human_labels, 'annotator_language': annotator_language, 'stages': list(stages)}


def judgment_row(common, *, target_item_id, judgments, stages=(), judgments_second=None):
    """Judge outputs for one earlier row (joined back by target_item_id); `judgments_second` from a second judge family."""
    return {**common, 'kind': 'judgment', 'target_item_id': target_item_id, 'judgments': judgments,
            'judgments_second': judgments_second, 'stages': list(stages)}


def judge_sanity_row(common, *, target_item_id, checks, stages=()):
    """Planted-defect checks of the judge on one authored task (see experiments.judge_sanity)."""
    return {**common, 'kind': 'judge_sanity', 'target_item_id': target_item_id, 'checks': list(checks), 'stages': list(stages)}
