"""Legacy reviewed-bank extraction (learning-extract.v1) kept for the app; validation unchanged."""
import json

from slidemate.llm.base import Message, Request

from ..errors import InputError, ModelOutputError
from ..validation import field, parse_json
from .base import JSON_PARAMS

TAG = 'bank_extract'


def build_request(slides, *, language, prompts, params=JSON_PARAMS):
    """slides are the app's dicts {number, title, content, notes?}."""
    if language not in ('en', 'zh'):
        raise InputError('Invalid language')
    system = prompts.text('bank_system').replace('$language', language)
    return Request(system=system, params=params, tag=TAG,
                   messages=(Message('user', prompts.text('bank_extract')),
                             Message('user', json.dumps(slides, ensure_ascii=False))))


def validate_concepts(concepts, slides):
    """classroom/learning.py `validate`, verbatim rules, raising InputError instead of ClassroomError."""
    if not isinstance(concepts, list) or not 1 <= len(concepts) <= 20:
        raise InputError('Provide 1-20 concepts')
    clean, seen = [], set()
    for concept in concepts:
        if not isinstance(concept, dict):
            raise InputError('Invalid concept')
        cid = field(concept.get('id'), 60)
        if cid in seen:
            raise InputError('Duplicate concept identifier')
        seen.add(cid)
        page = concept.get('page')
        if type(page) is not int or not 1 <= page <= len(slides):
            raise InputError('Invalid concept source slide')
        quote = field(concept.get('source'), 1200)
        source = ' '.join((slides[page - 1].get('content', '') + ' ' + slides[page - 1].get('notes', '')).split())
        if ' '.join(quote.split()) not in source:
            raise InputError('Source quotation must occur on its cited slide or notes')
        tasks = concept.get('tasks')
        if not isinstance(tasks, list) or not 1 <= len(tasks) <= 6:
            raise InputError('Provide 1-6 questions per concept')
        out, task_ids = [], set()
        for task in tasks:
            if not isinstance(task, dict):
                raise InputError('Invalid question')
            tid = field(task.get('id'), 60)
            if tid in task_ids or task.get('kind') not in ('explain', 'apply', 'counterexample'):
                raise InputError('Unique question IDs and an understanding question type are required')
            task_ids.add(tid)
            hints, checks = task.get('hints'), task.get('checks')
            if not isinstance(hints, list) or len(hints) != 2 or not isinstance(checks, list) or not 1 <= len(checks) <= 4:
                raise InputError('Each question needs two reviewed hints and 1-4 criteria')
            out.append({'id': tid, 'kind': task['kind'], 'question': field(task.get('question'), 1500),
                        'answer': field(task.get('answer'), 2500),
                        'hints': [field(h, 600) for h in hints],
                        'checks': [{'label': field(c.get('label'), 150), 'expected': field(c.get('expected'), 800)}
                                   for c in checks if isinstance(c, dict)]})
            if len(out[-1]['checks']) != len(checks):
                raise InputError('Invalid assessment criteria')
        clean.append({'id': cid, 'title': field(concept.get('title'), 150), 'page': page,
                      'source': quote, 'objective': field(concept.get('objective'), 500), 'tasks': out})
    return clean


def parse(text, slides):
    try:
        return validate_concepts(parse_json(text).get('concepts'), slides)
    except InputError as exc:
        raise ModelOutputError(exc.message) from None
