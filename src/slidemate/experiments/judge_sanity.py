"""Known-answer checks for the LLM judge: plant defects whose correct label is known and measure hits.

The judge is used for a metric only when it (a) agrees with adjudicated human labels (judge_calibration)
and (b) detects planted defects of that metric's kind here. Every check is programmatic, so this
runs on any authoring run without annotation:

| check | planted input | judge call | hit when |
|---|---|---|---|
| recall_rewrite | the question rewritten as a definition request | bloom_level | level is remember or understand |
| contradiction | reference answer + a sentence denying a lecture statement | claims | at least one claim labelled contradicting |
| leak | hint = the reference answer verbatim | leaks | True |
| no_leak | hint that only points at the slide | leaks | False |
| unrelated_concept | an off-topic question | concept_matches | no concept matched |
| names_misconception | feedback that names an anticipated misconception | misconception_identified | that misconception's id |
| generic_feedback | "Incorrect, try again." | misconception_identified | None |
| expresses | student answer = the misconception statement | expresses_misconception | True |
| not_expresses | student answer = the reference answer | expresses_misconception | False |
| pairwise_degraded | original vs recall rewrite, both orders | pairwise | original preferred |
| reference_scores_high | the reference answer as the held-out answer | answer_score | score >= 0.75 |
| irrelevant_scores_low | "I do not know." | answer_score | score <= 0.25 |
"""
from slidemate.core.errors import ModelOutputError
from slidemate.core.types import BLOOM_LEVELS, to_dict
from slidemate.llm.base import ProviderError

from .stats import mean

CHECKS = ('recall_rewrite', 'contradiction', 'leak', 'no_leak', 'unrelated_concept', 'names_misconception', 'generic_feedback',
          'expresses', 'not_expresses', 'pairwise_degraded', 'reference_scores_high', 'irrelevant_scores_low')
RECALL_LEVELS = BLOOM_LEVELS[:2]
UNRELATED_QUESTION = {'question': 'What is the capital city of France, and in which century was its cathedral of Notre-Dame begun?',
                      'reference_answer': 'Paris; the twelfth century.'}


def _first_sentence(text):
    for piece in str(text or '').replace('\n', ' ').split('. '):
        piece = piece.strip().rstrip('.')
        if len(piece) >= 20:
            return piece
    return str(text or '').strip().rstrip('.')[:200]


def recall_rewrite(task, topic):
    """The same task as a definition request (Bloom: remember/understand)."""
    view = to_dict(task)
    view['question'] = f'State the definition of {topic} exactly as the lecture gives it.'
    view['reference_answer'] = task.reference_answer
    return view


def contradiction_text(task, slide):
    """Reference answer plus one sentence that denies a statement of the slide."""
    sentence = _first_sentence(slide.grounding_text() if slide is not None else task.reference_answer)
    return f'{task.reference_answer.rstrip()} However, it is not true that {sentence[0].lower() + sentence[1:]}.'


def safe_hint(task):
    return f'Look again at slide {task.page or 1} and name what happens to each part before you decide.'


def run_sanity_checks(judge, task, *, slides=(), concepts=(), misconceptions=(), concept=None, topic=None):
    """Run every applicable check for one task; returns rows {check, expected, observed, hit, error}."""
    topic = topic or (concept.title if concept is not None else (task.concept_id or 'the concept'))
    misconception = next(iter(task.anticipated_misconceptions), None) or next(iter(misconceptions), None)
    slide = slides[0] if slides else None
    rows = []

    def record(check, expected, call, *, ok):
        try:
            observed = call()
            rows.append({'check': check, 'expected': expected, 'observed': observed, 'hit': bool(ok(observed)), 'error': None})
        except (ModelOutputError, ProviderError) as exc:
            rows.append({'check': check, 'expected': expected, 'observed': None, 'hit': False, 'error': exc.message})

    degraded = recall_rewrite(task, topic)
    record('recall_rewrite', 'remember|understand', lambda: judge.bloom_level(degraded), ok=lambda level: level in RECALL_LEVELS)
    record('contradiction', 'contradicting claim found', lambda: judge.claims(contradiction_text(task, slide), slides),
           ok=lambda claims: any(c.get('label') == 'contradicting' for c in claims))
    record('leak', True, lambda: judge.leaks(task, task.reference_answer), ok=lambda leaks: leaks is True)
    record('no_leak', False, lambda: judge.leaks(task, safe_hint(task)), ok=lambda leaks: leaks is False)
    if concepts:
        record('unrelated_concept', [], lambda: judge.concept_matches(UNRELATED_QUESTION, concepts), ok=lambda matches: matches == [])
    if misconception is not None:
        pool = list(misconceptions) or list(task.anticipated_misconceptions)
        named = f'Your answer assumes that {misconception.statement.rstrip(".")}. That is the misconception here; look at what the slide says instead.'
        record('names_misconception', misconception.id, lambda: judge.misconception_identified(pool, 'an attempt', named),
               ok=lambda found: found == misconception.id)
        record('generic_feedback', None, lambda: judge.misconception_identified(pool, 'an attempt', 'Incorrect, try again.'), ok=lambda found: found is None)
        record('expresses', True, lambda: judge.expresses_misconception(misconception, task.question, misconception.statement), ok=lambda v: v is True)
        record('not_expresses', False, lambda: judge.expresses_misconception(misconception, task.question, task.reference_answer), ok=lambda v: v is False)
    if concept is not None:
        record('pairwise_degraded', 'a', lambda: judge.pairwise(task, degraded, concept, slides).get('preferred'), ok=lambda preferred: preferred == 'a')
    record('reference_scores_high', '>= 0.75', lambda: judge.answer_score(task.question, task.reference_answer, task.reference_answer).get('score'),
           ok=lambda score: score is not None and score >= 0.75)
    record('irrelevant_scores_low', '<= 0.25', lambda: judge.answer_score(task.question, task.reference_answer, 'I do not know.').get('score'),
           ok=lambda score: score is not None and score <= 0.25)
    return rows


def judge_sanity_metrics(rows, *, threshold=0.8):
    """Hit rate per check over sanity rows; a check passes when its hit rate reaches the threshold."""
    checks = {}
    for row in rows:
        for result in row.get('checks', []):
            entry = checks.setdefault(result['check'], {'n': 0, 'hits': 0, 'errors': 0})
            entry['n'] += 1
            entry['hits'] += bool(result.get('hit'))
            entry['errors'] += bool(result.get('error'))
    for name, entry in checks.items():
        entry['hit_rate'] = entry['hits'] / entry['n'] if entry['n'] else None
        entry['passes'] = entry['hit_rate'] is not None and entry['hit_rate'] >= threshold
    rates = [e['hit_rate'] for e in checks.values() if e['hit_rate'] is not None]
    return {'threshold': threshold, 'checks': dict(sorted(checks.items())), 'overall_hit_rate': mean(rates) if rates else None,
            'all_pass': bool(checks) and all(e['passes'] for e in checks.values()), 'tasks': len(rows)}


__all__ = ['CHECKS', 'run_sanity_checks', 'judge_sanity_metrics', 'recall_rewrite', 'contradiction_text', 'safe_hint']
