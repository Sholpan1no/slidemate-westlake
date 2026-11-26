"""Question-generation baselines: Plain LLM, Bloom-CoT, and archived NotebookLM.

The Auto-Slides helper is retained only for explicit historical reproduction; it is not
dispatched as an active baseline. Tutoring baselines live in simulate.tutoring_condition.
"""
from dataclasses import replace

from slidemate.core.agents.base import JSON_PARAMS, call_json_staged, json_request, slides_payload
from slidemate.core.errors import ModelOutputError
from slidemate.core.policy import DEFAULT_BLOOM_MIX
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import BLOOM_LEVELS, Option, Slide, Task, TaskKind
from slidemate.core.validation import field

QUESTION_BASELINES = ('plain_llm', 'bloom_cot', 'notebooklm')


def _parse_tasks(data, *, count, prefix, with_bloom=False):
    tasks = data.get('tasks')
    if not isinstance(tasks, list) or len(tasks) != count:
        raise ModelOutputError(f'Provide exactly {count} tasks')
    out = []
    for index, item in enumerate(tasks, 1):
        if not isinstance(item, dict):
            raise ModelOutputError('Invalid task')
        bloom = str(item.get('bloom', '') or '').strip().lower() or None
        if with_bloom and bloom not in BLOOM_LEVELS:
            raise ModelOutputError('Unknown Bloom level')
        out.append(Task(id=f'{prefix}{index}', kind=TaskKind.OPEN, question=field(item.get('question'), 1500, what='question'),
                        reference_answer=field(item.get('reference_answer'), 3000, what='reference answer'), bloom=bloom))
    return tuple(out)


def plain_llm(lecture, provider, *, count, language=None, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1, stages=None, slides=None):
    """One instruction: write `count` practice questions on the lecture."""
    language = language or lecture.deck.language
    data = {'language': language, 'slides': slides_payload(slides or lecture.deck.slides), 'count': count}
    request = json_request(prompts.text('baseline_plain'), data, tag='baseline_plain', params=params)
    return call_json_staged(provider, request, stages, retries=retries, parse=lambda d: _parse_tasks(d, count=count, prefix='plain-q'))


def bloom_cot(lecture, provider, *, count, levels=None, language=None, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1, stages=None):
    """Bloom-level definitions plus chain-of-thought planning before each question (Scaria et al. 2024)."""
    language = language or lecture.deck.language
    levels = list(levels or DEFAULT_BLOOM_MIX)
    targets = [levels[i % len(levels)] for i in range(count)]
    data = {'language': language, 'slides': slides_payload(lecture.deck.slides), 'count': count, 'levels': targets}
    request = json_request(prompts.text('baseline_bloom_cot'), data, tag='baseline_bloom_cot', params=params)
    return call_json_staged(provider, request, stages, retries=retries, parse=lambda d: _parse_tasks(d, count=count, prefix='bloomcot-q', with_bloom=True))


def autoslides_prompt(lecture, provider, *, count, language=None, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1, stages=None):
    """Historical reproduction helper, excluded from current baseline dispatch.

    Applies the Plain LLM prompt to a lecture restructured by the external Auto-Slides pipeline.

    Store Auto-Slides output as archive/autoslides.jsonl rows {"page", "title", "text"}.
    """
    rows = lecture.archived('autoslides')
    if not rows:
        raise ValueError('Run the Auto-Slides pipeline first and store its output in archive/autoslides.jsonl')
    slides = tuple(Slide(int(r.get('page', i)), str(r.get('title', '')), str(r.get('text', ''))) for i, r in enumerate(rows, 1))
    tasks = plain_llm(lecture, provider, count=count, language=language, prompts=prompts, params=params, retries=retries, stages=stages, slides=slides)
    return tuple(replace(t, id=t.id.replace('plain-', 'autoslides-')) for t in tasks)


def notebooklm(lecture, *, count=None, per_concept=None):
    """Import archived NotebookLM quiz items: archive/notebooklm.jsonl rows
    {"question", "reference_answer" or "explanation", "options": [{"id","text","correct"}]?, "concept_id"?, "accessed_at"}."""
    rows = lecture.archived('notebooklm')
    if not rows:
        raise ValueError('No archived NotebookLM output in archive/notebooklm.jsonl')
    tasks = []
    for index, row in enumerate(rows, 1):
        options = tuple(Option(str(o.get('id', 'abcd'[i] if i < 4 else str(i))), str(o.get('text', '')), bool(o.get('correct')))
                        for i, o in enumerate(row.get('options') or []))
        tasks.append(Task(id=f'notebooklm-q{index}', kind=TaskKind.MCQ if options else TaskKind.OPEN,
                          question=field(row.get('question'), 1500, what='question'),
                          reference_answer=field(row.get('reference_answer') or row.get('explanation'), 3000, what='explanation'),
                          concept_id=row.get('concept_id'), options=options))
    if per_concept:
        kept, seen = [], {}
        for t in tasks:
            seen[t.concept_id] = seen.get(t.concept_id, 0) + 1
            if seen[t.concept_id] <= per_concept:
                kept.append(t)
        tasks = kept
    return tuple(tasks[:count] if count else tasks)


def generate_baseline(name, lecture, provider, *, count, **kw):
    if name == 'plain_llm':
        return plain_llm(lecture, provider, count=count, **kw)
    if name == 'bloom_cot':
        return bloom_cot(lecture, provider, count=count, **kw)
    if name == 'autoslides_prompt':
        raise ValueError('Auto-Slides + prompt is a retired question-generation baseline; '
                         'Auto-Slides is scoped as an auxiliary student-question-driven slide tool.')
    if name == 'notebooklm':
        return notebooklm(lecture, count=count)
    raise ValueError(f'Unknown question-generation baseline: {name}')


__all__ = ['QUESTION_BASELINES', 'plain_llm', 'bloom_cot', 'autoslides_prompt', 'notebooklm', 'generate_baseline']
