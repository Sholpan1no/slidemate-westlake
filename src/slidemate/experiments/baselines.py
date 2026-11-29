"""Question-generation baselines: Plain LLM, Bloom-CoT, and archived NotebookLM.

The Auto-Slides helper is retained only for explicit historical reproduction; it is not
dispatched as an active baseline. Tutoring baselines live in simulate.tutoring_condition.
"""
from dataclasses import replace

from slidemate.core.agents.base import JSON_PARAMS, call_json_staged, images_for, json_request, slides_payload
from slidemate.core.errors import ModelOutputError
from slidemate.core.policy import DEFAULT_BLOOM_MIX
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import BLOOM_LEVELS, Option, Slide, Task, TaskKind
from slidemate.core.validation import field, model_field

QUESTION_BASELINES = ('plain_llm', 'bloom_cot', 'notebooklm')


def _parse_tasks(data, *, count, prefix, with_bloom=False, questions_only=False, allow_partial=False):
    tasks = data.get('tasks')
    valid_count = bool(tasks) if isinstance(tasks, list) and allow_partial else isinstance(tasks, list) and len(tasks) == count
    if not valid_count:
        raise ModelOutputError(f'Provide exactly {count} tasks')
    out = []
    for index, item in enumerate(tasks, 1):
        if not isinstance(item, dict):
            raise ModelOutputError('Invalid task')
        bloom = str(item.get('bloom', '') or '').strip().lower() or None
        if with_bloom and bloom not in BLOOM_LEVELS:
            raise ModelOutputError('Unknown Bloom level')
        out.append(Task(id=f'{prefix}{index}', kind=TaskKind.OPEN, question=field(item.get('question'), 1500, what='question'),
                        reference_answer='' if questions_only else field(item.get('reference_answer'), 3000, what='reference answer'), bloom=bloom))
    return tuple(out)


def plain_llm(lecture, provider, *, count, language=None, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1, stages=None, slides=None, include_images=False, allow_partial=False):
    """One instruction: write `count` practice questions on the lecture."""
    language = language or lecture.deck.language
    source_slides = slides or lecture.deck.slides
    data = {'language': language, 'slides': slides_payload(source_slides), 'count': count}
    images = images_for(source_slides, enabled=include_images, limit=len(source_slides))
    if include_images and len(images) != len(source_slides):
        raise ValueError('Plain LLM image input requires an image for every lecture page')
    request = json_request(prompts.text('baseline_plain'), data, tag='baseline_plain', params=params, images=images)
    return call_json_staged(provider, request, stages, retries=retries, parse=lambda d: _parse_tasks(d, count=count, prefix='plain-q', questions_only=True, allow_partial=allow_partial))


def bloom_cot(lecture, provider, *, count, levels, language=None, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=0, stages=None, include_images=False):
    """Bloom-level definitions plus chain-of-thought planning before each question (Scaria et al. 2024)."""
    language = language or lecture.deck.language
    if len(levels) != count or any(level not in BLOOM_LEVELS for level in levels):
        raise ValueError('Bloom targets must contain one valid level per question')
    slides = lecture.deck.slides
    images = images_for(slides, enabled=include_images, limit=len(slides))
    if include_images and len(images) != len(slides):
        raise ValueError('Bloom-CoT image input requires an image for every lecture page')
    data = {'language': language, 'slides': slides_payload(slides), 'count': count, 'levels': list(levels)}
    request = json_request(prompts.text('baseline_bloom_cot'), data, tag='baseline_bloom_cot', params=params, images=images)
    def parse(data):
        items = data.get('tasks')
        if not isinstance(items, list) or len(items) != count:
            raise ModelOutputError(f'Provide exactly {count} tasks')
        parsed = []
        for i, item in enumerate(items):
            if not isinstance(item, dict) or 'reference_answer' in item or item.get('bloom') != levels[i]:
                raise ModelOutputError(f'Invalid Bloom task at position {i + 1}')
            task = Task(id=f'bloomcot-q{i + 1}', kind=TaskKind.OPEN,
                        question=model_field(item.get('question'), 1500, what='question'),
                        reference_answer='', bloom=levels[i])
            parsed.append((task, model_field(item.get('reasoning'), 3000, what='reasoning')))
        return tuple(parsed)
    return call_json_staged(provider, request, stages, retries=retries, parse=parse)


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
