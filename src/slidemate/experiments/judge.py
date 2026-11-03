"""The LLM judge of the paper (Section 4.5): generation labels, tutoring labels and judge calibration.

Every method builds exactly the JSON its prompt file describes (judge-*.v1.txt), parses the JSON
object the model returns, validates the contract (raising ModelOutputError so `call_json` re-asks),
and returns plain typed values. Tasks may be `Task` dataclasses or their `to_dict` form (JSONL rows);
the judge only ever sees the question, the reference answer and the options, never rubric or hints.
"""
import math
import re
import unicodedata
from collections.abc import Mapping

from slidemate.core.agents.base import JSON_PARAMS, call_json, json_request, responses_summary, slide_payload
from slidemate.core.errors import ModelOutputError
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import BLOOM_LEVELS, to_dict

from .stats import cohen_kappa, krippendorff_alpha

CLAIM_LABELS = ('supported', 'contradicting', 'beyond_correct', 'beyond_incorrect')
RATING_CRITERIA = ('correctness', 'clarity', 'alignment', 'diagnostic_value')
PAIRWISE_SIDES = ('a', 'b', 'tie')
CALIBRATION_KINDS = ('categorical', 'ordinal', 'rating')
CALIBRATION_THRESHOLD = 0.6
_NULL_WORDS = ('', 'null', 'none')


# --------------------------------------------------------------------------- payload helpers

def _get(obj, key, default=None):
    """Attribute or key lookup, so dataclasses and their JSON dicts are handled alike."""
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _text(value):
    return '' if value is None else str(value)


def task_view(task):
    """question, reference_answer and options (when present) of a Task or its to_dict form."""
    if task is None:
        raise ValueError('A task is required')
    data = task if isinstance(task, Mapping) else to_dict(task)
    view = {'question': _text(data.get('question')), 'reference_answer': _text(data.get('reference_answer'))}
    options = data.get('options') or []
    if options:
        view['options'] = [{'id': _text(_get(o, 'id')), 'text': _text(_get(o, 'text')), 'correct': bool(_get(o, 'correct', False))}
                           for o in options]
    return view


def concept_view(concept):
    if concept is None:
        return None
    return {'id': _text(_get(concept, 'id')), 'title': _text(_get(concept, 'title')), 'definition': _text(_get(concept, 'definition'))}


def misconception_view(misconception):
    return {'id': _text(_get(misconception, 'id')), 'statement': _text(_get(misconception, 'statement'))}


def slides_view(slides, *, limit=10000):
    """Slide payloads for Slide dataclasses or deck.json page dicts."""
    out = []
    for slide in slides or ():
        if isinstance(slide, Mapping):
            out.append({'page': slide.get('page'), 'title': _text(slide.get('title'))[:200], 'text': _text(slide.get('text'))[:limit],
                        'notes': _text(slide.get('notes'))[:limit // 2], 'transcript': _text(slide.get('transcript'))[:limit]})
        else:
            out.append(slide_payload(slide, limit=limit))
    return out


# --------------------------------------------------------------------------- contract parsers

def _require(condition, message):
    if not condition:
        raise ModelOutputError(message)


def _string_list(value, what):
    _require(isinstance(value, list) and all(isinstance(v, str) for v in value), f'{what} must be a list of strings')
    return value


def _rationale(data):
    value = data.get('rationale')
    return value.strip() if isinstance(value, str) else ''


def _parse_level(data):
    level = data.get('level')
    _require(isinstance(level, str), 'The judge must return a Bloom "level"')
    level = level.strip().lower()
    _require(level in BLOOM_LEVELS, f'Bloom level must be one of {BLOOM_LEVELS}')
    return level


def _parse_claims(data):
    claims = data.get('claims')
    _require(isinstance(claims, list), 'The judge must return a "claims" list')
    out = []
    for item in claims:
        _require(isinstance(item, Mapping), 'Each claim must be an object')
        claim, label = item.get('claim'), item.get('label')
        _require(isinstance(claim, str) and claim.strip(), 'Each claim needs non-empty text')
        _require(isinstance(label, str), 'Each claim needs a label')
        label = label.strip().lower()
        _require(label in CLAIM_LABELS, f'Claim label must be one of {CLAIM_LABELS}')
        out.append({'claim': claim.strip(), 'label': label})
    return out


def _scale_value(value, name):
    """An integer 1..5 (integral floats accepted); anything else violates the contract."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    _require(isinstance(value, int) and not isinstance(value, bool), f'Rating "{name}" must be an integer')
    _require(1 <= value <= 5, f'Rating "{name}" must lie in 1..5')
    return value


def _parse_rating(data):
    rating = {name: _scale_value(data.get(name), name) for name in RATING_CRITERIA}
    rating['rationale'] = _rationale(data)
    return rating


def _parse_preference(data):
    preferred = data.get('preferred')
    _require(isinstance(preferred, str), 'The judge must return "preferred"')
    preferred = preferred.strip().lower()
    _require(preferred in PAIRWISE_SIDES, 'preferred must be "a", "b" or "tie"')
    return preferred, _rationale(data)


def _parse_identified(data, known):
    identified = data.get('identified')
    if identified is None:
        return None
    _require(isinstance(identified, str), '"identified" must be a misconception id or null')
    identified = identified.strip()
    if identified.lower() in _NULL_WORDS:
        return None
    return identified if identified in known else None


def _parse_score(data):
    correct, score = data.get('correct'), data.get('score')
    _require(isinstance(correct, bool), '"correct" must be true or false')
    _require(isinstance(score, (int, float)) and not isinstance(score, bool) and math.isfinite(score), '"score" must be a number')
    return {'correct': correct, 'score': min(1.0, max(0.0, float(score))), 'rationale': _rationale(data)}


def _parse_flag(name):
    def parse(data):
        value = data.get(name)
        _require(isinstance(value, bool), f'"{name}" must be true or false')
        return value
    return parse


# --------------------------------------------------------------------------- the judge

class Judge:
    """One judge model behind every judged label; `stages` records usage per call for the runner."""

    def __init__(self, provider, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1):
        self.provider = provider
        self.prompts = prompts
        self.params = params
        self.retries = retries
        self.stages = []
        self.calls = 0

    def _ask(self, role, data, parse):
        request = json_request(self.prompts.text(role), data, tag=role, params=self.params)
        try:
            value, responses = call_json(self.provider, request, parse=parse, retries=self.retries)
        except ModelOutputError as exc:
            self.calls += self.retries + 1
            self.stages.append({'role': role, 'calls': self.retries + 1, 'error': exc.message})
            raise
        self.calls += len(responses)
        self.stages.append({'role': role, **responses_summary(responses)})
        return value

    def concept_matches(self, task, concepts):
        """Ids of the given instructor concepts the question tests (unknown ids are dropped, order kept)."""
        known = [_text(_get(c, 'id')) for c in concepts]
        data = {'concepts': [concept_view(c) for c in concepts], 'question': task_view(task)}

        def parse(out):
            matches = set(_string_list(out.get('matches'), '"matches"'))
            return [cid for cid in known if cid in matches]
        return self._ask('judge_concept', data, parse)

    def bloom_level(self, task):
        """The revised-Bloom level a correct answer requires; one of BLOOM_LEVELS."""
        return self._ask('judge_bloom', task_view(task), _parse_level)

    def claims(self, text, slides):
        """FActScore-style atomic claims of `text` labelled against the slides: [{'claim', 'label'}]."""
        return self._ask('judge_claims', {'text': _text(text), 'slides': slides_view(slides)}, _parse_claims)

    def rating(self, task, concept, slides):
        """1-5 ratings on correctness, clarity, alignment and diagnostic_value (plus the rationale)."""
        view = task_view(task)
        data = {'question': view['question'], 'reference_answer': view['reference_answer'], 'options': view.get('options', []),
                'concept': concept_view(concept), 'slides': slides_view(slides)}
        return self._ask('judge_rating', data, _parse_rating)

    def pairwise(self, task_a, task_b, concept, slides):
        """Blind preference between two questions, judged in both orders; disagreement counts as a tie."""
        base = {'concept': concept_view(concept), 'slides': slides_view(slides)}
        views = {'a': task_view(task_a), 'b': task_view(task_b)}
        orders, votes, rationales = [], [], []
        for swap in (False, True):
            data = {**base, 'a': views['b' if swap else 'a'], 'b': views['a' if swap else 'b']}
            raw, rationale = self._ask('judge_pairwise', data, _parse_preference)
            orders.append(raw)
            rationales.append(rationale)
            votes.append({'a': 'b', 'b': 'a'}.get(raw, raw) if swap else raw)
        preferred = votes[0] if votes[0] == votes[1] else 'tie'
        return {'preferred': preferred, 'orders': orders, 'votes': votes, 'rationales': rationales}

    def misconception_identified(self, misconceptions, student_answer, response):
        """Id of the listed misconception the response identifies, or None."""
        known = {_text(_get(m, 'id')) for m in misconceptions}
        data = {'misconceptions': [misconception_view(m) for m in misconceptions], 'student_answer': _text(student_answer),
                'response': _text(response)}
        return self._ask('judge_misconception', data, lambda out: _parse_identified(out, known))

    def expresses_misconception(self, misconception, question, answer):
        """Whether a student's answer expresses the misconception (seeding check of Section 4.3)."""
        statement = misconception if isinstance(misconception, str) else _get(misconception, 'statement')
        data = {'misconception': _text(statement), 'question': _text(question), 'answer': _text(answer)}
        return self._ask('judge_expresses', data, _parse_flag('expresses'))

    def answer_score(self, question, reference_answer, answer):
        """{'correct': bool, 'score': float in [0, 1]} for an answer to a held-out question."""
        data = {'question': _text(question), 'reference_answer': _text(reference_answer), 'answer': _text(answer)}
        return self._ask('judge_answer', data, _parse_score)

    def leaks(self, task, hint):
        """Whether the hint reveals the answer early."""
        view = task_view(task)
        data = {'question': view['question'], 'reference_answer': view['reference_answer'], 'hint': _text(hint)}
        return self._ask('judge_leakage', data, _parse_flag('leaks'))


# --------------------------------------------------------------------------- keyword lower bound

def _is_cjk(char):
    return unicodedata.name(char, '').startswith(('CJK', 'HIRAGANA', 'KATAKANA', 'HANGUL'))


def _word_char(char):
    """Characters that extend a word (so a phrase inside them is not a whole-phrase match)."""
    return char.isalnum() and not _is_cjk(char)


def _phrase_occurs(phrase, text):
    pattern = r'\s+'.join(re.escape(part) for part in phrase.split())
    for match in re.finditer(pattern, text):
        start, end = match.span()
        before_ok = start == 0 or not (_word_char(text[start - 1]) and _word_char(phrase[0]))
        after_ok = end == len(text) or not (_word_char(text[end - 1]) and _word_char(text[end]))
        if before_ok and after_ok:
            return True
    return False


def keyword_matches(question_text, keywords):
    """Concept ids whose keywords occur in the text as case-insensitive whole phrases (coverage lower bound)."""
    text = _text(question_text).casefold()
    matched = []
    for concept_id, phrases in keywords.items():
        for phrase in ([phrases] if isinstance(phrases, str) else phrases):
            phrase = ' '.join(_text(phrase).casefold().split())
            if phrase and _phrase_occurs(phrase, text):
                matched.append(concept_id)
                break
    return matched


# --------------------------------------------------------------------------- calibration

def calibration(judge_values, human_values, *, kind, labels=None, threshold=CALIBRATION_THRESHOLD):
    """Judge-human agreement on the annotated sample: kappa, quadratic kappa_w or interval alpha, and whether it passes."""
    if kind not in CALIBRATION_KINDS:
        raise ValueError(f'kind must be one of {CALIBRATION_KINDS}')
    judge_values, human_values = list(judge_values), list(human_values)
    if len(judge_values) != len(human_values):
        raise ValueError('judge and human values must have the same length')
    pairs = [(j, h) for j, h in zip(judge_values, human_values) if j is not None and h is not None]
    judge, human = [p[0] for p in pairs], [p[1] for p in pairs]
    if kind == 'categorical':
        statistic, value = 'kappa', cohen_kappa(judge, human, labels=labels)['kappa']
    elif kind == 'ordinal':
        statistic, value = 'kappa_w', cohen_kappa(judge, human, weights='quadratic', labels=labels)['kappa']
    else:
        statistic, value = 'alpha', krippendorff_alpha([[j, h] for j, h in pairs], level='interval')
    return {'n': len(pairs), 'kind': kind, 'statistic': statistic, 'value': value, 'threshold': threshold,
            'passes': value is not None and value >= threshold}


__all__ = ['Judge', 'CLAIM_LABELS', 'RATING_CRITERIA', 'PAIRWISE_SIDES', 'CALIBRATION_KINDS', 'CALIBRATION_THRESHOLD',
           'task_view', 'concept_view', 'misconception_view', 'slides_view', 'keyword_matches', 'calibration']
