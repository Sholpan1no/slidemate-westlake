"""Fixed pre-quality question budget around the existing SlideMate authoring agents.

The Curator retains its natural catalog size. Every catalog concept gets a slot;
remaining slots cycle over source-support priority, never over generated quality.
The original author_deck, prompts, policy defaults and agent parsers are unchanged.
"""
from copy import deepcopy
from dataclasses import dataclass, replace
import hashlib
import json

from ..agents.base import JSON_PARAMS, slide_payload, slides_payload
from ..errors import CoreError, InputError
from ..prompts import DEFAULT_PROMPTS
from ..types import AuthoredItem, Bank, to_dict
from ...llm.base import ProviderError
from .authoring import AuthoringOutcome, author_unit, build_catalog, concept_slides


@dataclass(frozen=True)
class BudgetedOutcome:
    outcome: AuthoringOutcome
    allocation: dict


def _allocation(deck, catalog, policy, budget):
    concepts = tuple(catalog.concepts)
    if not 2 <= len(concepts) <= budget:
        raise InputError('The natural Curator catalog must contain 2 to budget concepts; no question sampling or forced concepts are used.')
    if not policy.use_catalog or not policy.open_questions:
        raise InputError('Budgeted authoring requires catalog-based open-question authoring.')
    if len({c.id for c in concepts}) != len(concepts):
        raise InputError('Budgeted catalog contains duplicate concept identifiers.')
    if policy.require_task_plan and any(not c.task_kinds or not c.kind_rationale or any(k not in policy.kinds for k in c.task_kinds) for c in concepts):
        raise InputError('Every concept needs an allowed source-supported task-kind plan.')
    contexts = {c.id: tuple(replace(slide, **slide_payload(slide)) for slide in concept_slides(deck, c)) for c in concepts}
    if any(not slides for slides in contexts.values()):
        raise InputError('Every catalog concept needs existing source context pages.')
    # This is an allocation proxy, not a semantic coverage score or quality weight.
    priority = sorted(concepts, key=lambda c: (-len(contexts[c.id]),
                        -sum(len(s.grounding_text()) for s in contexts[c.id]), c.page, c.id))
    chosen = list(concepts)
    chosen.extend(priority[i % len(priority)] for i in range(budget - len(chosen)))
    kinds = tuple(dict.fromkeys(policy.kinds))
    used = {c.id: set() for c in concepts}
    slots, cursor, local_counts = [], 0, {c.id: 0 for c in concepts}
    for index, concept in enumerate(chosen):
        if policy.require_task_plan:
            kind = concept.task_kinds[local_counts[concept.id] % len(concept.task_kinds)]
        else:
            if len(used[concept.id]) == len(kinds):
                used[concept.id].clear()
            while kinds[cursor % len(kinds)] in used[concept.id]:
                cursor += 1
            kind = kinds[cursor % len(kinds)]
            cursor += 1
        used[concept.id].add(kind)
        local_counts[concept.id] += 1
        slots.append({'slot_id': f'q{index + 1:02d}', 'slot_index': index,
                      'concept_id': concept.id, 'kind': kind,
                      'task_id': f'{concept.id}-q{local_counts[concept.id]}',
                      'source_context_pages': [s.page for s in contexts[concept.id]]})
        if policy.require_task_plan:
            slots[-1].update(kind_selection='curator_source_plan_before_drafting',
                             planned_kinds=list(concept.task_kinds), kind_rationale=concept.kind_rationale)
    units = []
    offset = 0
    for concept in concepts:
        allocated = [slot for slot in slots if slot['concept_id'] == concept.id]
        effective = replace(policy, kinds=tuple(slot['kind'] for slot in allocated))
        units.append({'concept_id': concept.id, 'concept': to_dict(concept), 'slots': [slot['slot_id'] for slot in allocated],
                      'kinds': list(effective.kinds), 'source_context_pages': [s.page for s in contexts[concept.id]],
                      'context_selection': 'explicit context_pages union anchor and evidence; original deck order',
                      'declared_context_pages': list(concept.context_pages),
                      'context_rationale': concept.context_rationale,
                      'source_context_payload': slides_payload(contexts[concept.id]),
                      'source_context_sha256': hashlib.sha256(json.dumps(slides_payload(contexts[concept.id]), sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                      'truncated_pages': [s.page for s in concept_slides(deck, concept) if (len(s.title)>200 or len(s.text)>10000 or len(s.notes)>5000 or len(s.transcript)>10000)],
                      'source_context_characters': sum(len(s.grounding_text()) for s in contexts[concept.id]),
                      'effective_policy_sha': effective.sha(), 'bloom_index_offset': offset})
        offset += len(allocated)
    allocation = {'protocol': 'natural-catalog-fixed-budget-v1', 'deck_id': deck.id,
                  'revision': deck.revision, 'budget': budget, 'natural_concept_count': len(concepts),
                  'base_policy_sha': policy.sha(),
                  'method': 'One slot per natural concept; remaining slots round-robin in descending source-context page-count/character-count priority; ties by page/id.',
                  'priority_order': [c.id for c in priority], 'slots': slots, 'units': units,
                  'quality_selection': False, 'reference_concepts_supplied': False,
                  'coverage_limitation': 'All natural catalog concepts are allocated; this does not independently prove that the Curator covered every substantive lecture section.'}
    allocation['sha256'] = hashlib.sha256(json.dumps(allocation, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return allocation, contexts


def author_budgeted(deck, provider, policy, *, budget=12, prompts=DEFAULT_PROMPTS,
                    params=JSON_PARAMS, on_allocation=None, catalog=None, on_catalog=None, frozen_allocation=None, on_progress=None):
    """Return fixed slots, including failures, using unchanged Curator/Questioner/Critic.

    on_allocation receives a detached JSON-compatible dict before the first
    Questioner call, allowing the runner to durably freeze the entire allocation.
    on_progress receives detached cumulative items/stages after each completed unit.
    A concept-unit failure fills its declared slots with errors; no refill calls
    or quality-based replacement questions are made. Raw provider-call recording
    belongs outside this wrapper and must retain partial work on a unit failure.
    """
    if type(budget) is not int or budget < 2:
        raise InputError('Question budget must be an integer of at least two.')
    if not deck.slides:
        raise InputError('The lecture has no pages.')
    if not policy.use_catalog or not policy.open_questions:
        raise InputError('Budgeted authoring requires catalog-based open-question authoring.')
    if policy.use_images and sum(s.image is not None for s in deck.slides) > policy.max_images:
        raise InputError('Image limit would silently omit lecture pages; increase it or explicitly scope the input before generation.')
    stages = []
    catalog = catalog or build_catalog(deck, provider, policy, prompts=prompts, params=params, stages=stages)
    if catalog.deck_id != deck.id or catalog.revision != deck.revision:
        raise InputError('Frozen catalog does not match lecture revision')
    if policy.require_explicit_context and any(not c.context_pages or not c.context_rationale or not c.objective for c in catalog.concepts):
        raise InputError('Frozen catalog lacks explicit source context plans')
    if on_catalog:
        on_catalog(catalog)
    allocation, contexts = _allocation(deck, catalog, policy, budget)
    if frozen_allocation is not None and allocation != frozen_allocation:
        raise InputError('Frozen allocation differs from recomputed fixed slots and source context')
    if on_allocation:
        on_allocation(deepcopy(allocation))
    items = []
    for unit in allocation['units']:
        concept = catalog.concept(unit['concept_id'])
        effective = replace(policy, kinds=tuple(unit['kinds']))
        try:
            # Validate citations only against pages actually provided to these agents.
            scoped = replace(deck, slides=contexts[concept.id])
            authored = author_unit(concept, contexts[concept.id], scoped, provider, effective,
                                   language=deck.language, prompts=prompts, params=params,
                                   stages=stages, id_prefix=f'{concept.id}-q',
                                   index_offset=unit['bloom_index_offset'],
                                   accepted_tasks=tuple(i.task for i in items if i.status == 'ok' and i.task is not None))
        except Exception as exc:
            safe = exc.message if isinstance(exc, (CoreError, ProviderError)) else type(exc).__name__
            stages.append({'tag': 'budgeted_unit', 'concept_id': concept.id,
                           'error': safe, 'failure_type': type(exc).__name__})
            authored = [AuthoredItem(concept.id, concept.page, None, status='error', error=safe)]
        if len(authored) == len(unit['slots']):
            items.extend(authored)
        else:
            # The existing author_unit returns one invalid sentinel for a failed
            # multi-task JSON draft. Expand the outcome, never the model calls.
            failed = next((item for item in authored if item.task is None), None)
            status = failed.status if failed else 'error'
            error = failed.error if failed else 'Authoring result did not match the frozen slot allocation.'
            items.extend(AuthoredItem(concept.id, concept.page, None, status=status, error=error)
                         for _ in unit['slots'])
        if on_progress:
            on_progress(deepcopy(tuple(items)), deepcopy(tuple(stages)))
    bank = Bank(deck.id, deck.revision, tuple(item.task for item in items if item.task is not None), policy.sha())
    outcome = AuthoringOutcome(deck.id, deck.revision, policy.sha(), catalog, tuple(items), bank, tuple(stages))
    return BudgetedOutcome(outcome, allocation)
