"""Read-only post-generation review and deterministic slot-order selection."""
import re
from types import SimpleNamespace

from slidemate.core.agents import critic
from slidemate.core.errors import ModelOutputError
from slidemate.core.pipelines.authoring import concept_slides
from slidemate.core.pipelines.independent_gates import _masked_words
from slidemate.core.types import to_dict
from slidemate.core.validation import parse_json


def _words(task):
    return tuple(re.findall(r'\w+', (task['question'] + ' ' + (task.get('stimulus') or '')).casefold()))


def _masked(task):
    return _masked_words(SimpleNamespace(**task))


def select(items, allocation, reviews, target):
    """Select reviewed tasks by the frozen allocation order, without refill."""
    by_id = {item['task']['id']: item['task'] for item in items if item.get('task')}
    verdicts = {row['id']: row for row in reviews}
    kept, selected, dropped = [], [], []
    for slot in sorted(allocation['slots'], key=lambda row: row['slot_index']):
        task = by_id.get(slot['task_id'])
        if task is None:
            continue
        tid = task['id']
        if not verdicts.get(tid, {}).get('passed', False):
            dropped.append({'id': tid, 'reason': 'review_failed'})
            continue
        exact = next((old for old in kept if _words(task) == _words(old)), None)
        if exact is not None:
            dropped.append({'id': tid, 'reason': 'exact_dup', 'same_as': exact['id']})
            continue
        words = _masked(task)
        near = next((old for old in kept if
                     len(words & _masked(old)) / len(words | _masked(old)) >= 0.85
                     if words | _masked(old)), None)
        if near is not None:
            dropped.append({'id': tid, 'reason': 'near_dup', 'same_as': near['id']})
            continue
        kept.append(task)
        if len(selected) < target:
            selected.append(task)
    return selected, {'protocol': 'v14-reviewed-slot-order-v1', 'rule':
        'Review once; exact casefold word tokens; then masked-number word Jaccard >= 0.85; first kept slot wins.',
        'accepted_target': target, 'selected_ids': [task['id'] for task in selected],
        'survivor_count': len(kept), 'shortfall': max(0, target - len(selected)), 'dropped': dropped,
        'drop_counts': {reason: sum(row['reason'] == reason for row in dropped)
                        for reason in ('review_failed', 'exact_dup', 'near_dup')}}


def review(items, allocation, catalog, deck, provider, policy, prompts, params):
    """Retry malformed Critic output once; never retry a returned verdict."""
    concepts = {concept.id: concept for concept in catalog.concepts}
    tasks = {item.task.id: item.task for item in items if item.task is not None}
    rows = []
    for slot in sorted(allocation['slots'], key=lambda row: row['slot_index']):
        task = tasks.get(slot['task_id'])
        if task is None:
            continue
        concept = concepts[slot['concept_id']]
        request = critic.build_request(task, concept, concept_slides(deck, concept), language=deck.language,
            prompts=prompts, params=params, use_images=policy.use_images, max_images=policy.max_images)
        for attempt in (1, 2):
            try:
                response = provider.complete(request)
                verdict = critic.parse(parse_json(response.text), declared_bloom=task.bloom)
                rows.append({'id': task.id, 'slot_index': slot['slot_index'], 'attempts': attempt,
                             'passed': verdict.passed, 'verdict': to_dict(verdict), 'error': None})
                break
            except ModelOutputError as exc:
                if attempt == 1:
                    continue
                rows.append({'id': task.id, 'slot_index': slot['slot_index'], 'attempts': attempt,
                             'passed': False, 'verdict': None,
                             'error': {'type': type(exc).__name__, 'message': str(exc)}})
            except Exception as exc:
                rows.append({'id': task.id, 'slot_index': slot['slot_index'], 'attempts': attempt,
                             'passed': False, 'verdict': None,
                             'error': {'type': type(exc).__name__, 'message': str(exc)}})
                break
    return rows
