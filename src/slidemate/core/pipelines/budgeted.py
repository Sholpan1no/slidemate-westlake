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
from .independent_gates import VERBATIM_MODES, plan_slot


@dataclass(frozen=True)
class BudgetedOutcome:
    outcome: AuthoringOutcome
    allocation: dict


ALLOCATION_V1 = 'natural-catalog-fixed-budget-v1'
ALLOCATION_V2 = 'natural-catalog-fixed-budget-v2'
ALLOCATION_PROTOCOLS = (ALLOCATION_V1, ALLOCATION_V2)
_METHODS = {
    ALLOCATION_V1: 'One slot per natural concept; remaining slots round-robin in descending source-context page-count/character-count priority; ties by page/id.',
    ALLOCATION_V2: ('One slot per natural concept; each remaining slot goes, in the same page-count/character-count '
                    'priority order, to the next concept that still has a Curator-planned kind without a slot; '
                    'only when every planned kind holds a slot do the rest round-robin as in v1.'),
}


def _refill_order(concepts, priority, budget, protocol):
    """Concepts receiving slots beyond the first one per concept, in slot order.

    v2 spends refills on distinct planned kinds first: a second slot of the same kind
    on the same concept is the demand the slot planner most often rejects as a duplicate.
    It uses only the frozen catalog plan, never a quality score.
    """
    extra = budget - len(concepts)
    if protocol == ALLOCATION_V1:
        return [priority[i % len(priority)] for i in range(extra)]
    spare = {c.id: max(0, len(dict.fromkeys(c.task_kinds)) - 1) for c in concepts}
    order = []
    while len(order) < extra and any(spare.values()):
        for concept in priority:
            if len(order) < extra and spare[concept.id]:
                order.append(concept); spare[concept.id] -= 1
    order.extend(priority[i % len(priority)] for i in range(extra - len(order)))
    return order


def _allocation(deck, catalog, policy, budget, protocol=ALLOCATION_V1):
    if protocol not in ALLOCATION_PROTOCOLS:
        raise InputError(f'Unknown allocation protocol {protocol!r}')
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
    chosen.extend(_refill_order(concepts, priority, budget, protocol))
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
                      'effective_policy_sha': replace(policy, kinds=(kind,)).sha(),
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
                      'unit_allocation_policy_sha': effective.sha(), 'bloom_index_offset': offset})
        offset += len(allocated)
    allocation = {'protocol': protocol, 'deck_id': deck.id,
                  'revision': deck.revision, 'budget': budget, 'natural_concept_count': len(concepts),
                  'base_policy_sha': policy.sha(),
                  'method': _METHODS[protocol],
                  'priority_order': [c.id for c in priority], 'slots': slots, 'units': units,
                  'quality_selection': False, 'reference_concepts_supplied': False,
                  'draft_batch_size': 1, 'draft_order': 'concept units, then frozen slots within each unit',
                  'coverage_limitation': 'All natural catalog concepts are allocated; this does not independently prove that the Curator covered every substantive lecture section.'}
    allocation['sha256'] = hashlib.sha256(json.dumps(allocation, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return allocation, contexts


COVERAGE_MIN_BLOCK = 3        # pages; shorter uncovered runs are title/agenda/transition pages
COVERAGE_TRIGGER = 0.20       # fraction of lecture pages in uncovered blocks that triggers a pass


def _uncovered_blocks(deck, catalog):
    """Contiguous runs (>= COVERAGE_MIN_BLOCK pages) that no concept cites in any way."""
    covered = set()
    for c in catalog.concepts:
        covered |= {c.page, *c.context_pages, *(e.page for e in c.evidence)}
    blocks, run = [], []
    for slide in deck.slides:
        if slide.page in covered:
            if len(run) >= COVERAGE_MIN_BLOCK: blocks.append(run)
            run = []
        else:
            run.append(slide.page)
    if len(run) >= COVERAGE_MIN_BLOCK: blocks.append(run)
    return blocks


def coverage_pass(deck, catalog, provider, policy, *, prompts, params, stages):
    """Second Curator pass over a large content block the first catalog missed.

    Runs only when uncovered blocks hold >= COVERAGE_TRIGGER of the lecture's pages and
    the concept limit is not reached. The unchanged Curator prompt sees only those pages;
    its concepts are appended with new ids and the total never exceeds max_concepts.
    Returns (catalog, record); a failed pass keeps the first catalog and is recorded.
    """
    blocks = _uncovered_blocks(deck, catalog)
    pages = [p for b in blocks for p in b]
    room = policy.max_concepts - len(catalog.concepts)
    record = {'rule': 'coverage-pass-v1', 'min_block_pages': COVERAGE_MIN_BLOCK, 'trigger_fraction': COVERAGE_TRIGGER,
              'uncovered_blocks': [[b[0], b[-1]] for b in blocks], 'uncovered_pages': len(pages),
              'lecture_pages': len(deck.slides), 'first_pass_concepts': len(catalog.concepts), 'triggered': False}
    if not pages or len(pages) < COVERAGE_TRIGGER * len(deck.slides) or room < 1:
        return catalog, record
    record['triggered'] = True
    wanted = set(pages)
    sub = replace(deck, slides=tuple(sl for sl in deck.slides if sl.page in wanted))
    try:
        extra = build_catalog(sub, provider, replace(policy, max_concepts=room), prompts=prompts,
                              params=params, stages=stages)
    except (CoreError, ProviderError) as exc:
        record['error'] = exc.message
        return catalog, record
    used = {c.id for c in catalog.concepts}
    added, n = [], len(catalog.concepts)
    for concept in extra.concepts[:room]:
        n += 1
        while f'c{n}' in used: n += 1
        added.append(replace(concept, id=f'c{n}')); used.add(f'c{n}')
    record['added_concepts'] = [{'id': c.id, 'source_id': s.id, 'title': c.title, 'context_pages': list(c.context_pages)}
                                for c, s in zip(added, extra.concepts)]
    return replace(catalog, concepts=tuple(catalog.concepts) + tuple(added)), record


def author_budgeted(deck, provider, policy, *, budget=12, prompts=DEFAULT_PROMPTS,
                    params=JSON_PARAMS, on_allocation=None, catalog=None, on_catalog=None, frozen_allocation=None, on_progress=None,
                    independent_validation=False, allocation_protocol=ALLOCATION_V1,
                    dedup='semantic', accepted_target=None, coverage=False, exact_plan_text_check=True,
                    include_prior_questions=True, batch_by_concept=False):
    """Return fixed slots, including failures, using unchanged Curator/Questioner/Critic.

    on_allocation receives a detached JSON-compatible dict before the first
    Questioner call, allowing the runner to durably freeze the entire allocation.
    on_progress receives detached cumulative items/stages after each completed slot.
    A slot failure remains in its declared position; no refill calls
    or quality-based replacement questions are made. Raw provider-call recording
    belongs outside this wrapper and must retain partial work on a unit failure.
    """
    if type(budget) is not int or budget < 2:
        raise InputError('Question budget must be an integer of at least two.')
    if not deck.slides:
        raise InputError('The lecture has no pages.')
    if not policy.use_catalog or not policy.open_questions:
        raise InputError('Budgeted authoring requires catalog-based open-question authoring.')
    if independent_validation and not policy.critic_enabled:
        raise InputError('Independent validation requires the Critic gate to be enabled.')
    if policy.use_images and sum(s.image is not None for s in deck.slides) > policy.max_images:
        raise InputError('Image limit would silently omit lecture pages; increase it or explicitly scope the input before generation.')
    stages = []
    catalog = catalog or build_catalog(deck, provider, policy, prompts=prompts, params=params, stages=stages)
    coverage_record = None
    if coverage:
        catalog, coverage_record = coverage_pass(deck, catalog, provider, policy, prompts=prompts,
                                                 params=params, stages=stages)
    if catalog.deck_id != deck.id or catalog.revision != deck.revision:
        raise InputError('Frozen catalog does not match lecture revision')
    if policy.require_explicit_context and any(not c.context_pages or not c.context_rationale or not c.objective for c in catalog.concepts):
        raise InputError('Frozen catalog lacks explicit source context plans')
    if on_catalog:
        on_catalog(catalog)
    allocation, contexts = _allocation(deck, catalog, policy, budget, allocation_protocol)
    if coverage_record is not None:
        allocation['coverage_pass'] = coverage_record
        allocation['sha256'] = hashlib.sha256(json.dumps({k: v for k, v in allocation.items() if k != 'sha256'},
                                              sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if frozen_allocation is not None:
        if independent_validation:
            unplanned = deepcopy(frozen_allocation)
            for slot in unplanned.get('slots', ()):
                slot.pop('plan', None)
            unplanned['sha256'] = allocation['sha256']
            if unplanned != allocation or any('plan' not in slot for slot in frozen_allocation.get('slots', ())):
                raise InputError('Frozen allocation differs from recomputed slots, context or plans')
            digest = hashlib.sha256(json.dumps({k:v for k,v in frozen_allocation.items() if k!='sha256'},
                                    sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if frozen_allocation.get('sha256') != digest:
                raise InputError('Frozen planned allocation hash does not match its content')
            allocation = deepcopy(frozen_allocation)
        elif allocation != frozen_allocation:
            raise InputError('Frozen allocation differs from recomputed fixed slots and source context')
    if accepted_target is not None:
        if frozen_allocation is not None:
            raise InputError('Stopping at an accepted target cannot resume a frozen allocation.')
        if type(accepted_target) is not int or not 1 <= accepted_target <= budget:
            raise InputError('accepted_target must be an integer between 1 and the candidate budget.')
        return _author_until_target(deck, catalog, allocation, contexts, provider, policy, prompts=prompts,
            params=params, stages=stages, on_allocation=on_allocation, on_progress=on_progress,
            independent_validation=independent_validation, dedup=dedup, target=accepted_target,
            exact_plan_text_check=exact_plan_text_check)
    # Freeze every intended operation before any Questioner request.
    if independent_validation and frozen_allocation is None:
        planned = []
        for slot in allocation['slots']:
            concept = catalog.concept(slot['concept_id'])
            plan = plan_slot(provider, slot, concept, contexts[concept.id], planned, params=params, dedup=dedup)
            slot['plan'] = plan
            planned.append({'slot_id':slot['slot_id'], **plan})
        allocation['sha256'] = hashlib.sha256(json.dumps({k:v for k,v in allocation.items() if k!='sha256'},
                               sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if on_allocation:
        on_allocation(deepcopy(allocation))
    items = []
    accepted_plans = []
    for unit in allocation['units']:
        concept = catalog.concept(unit['concept_id'])
        if batch_by_concept:
            effective = replace(policy, kinds=tuple(unit['kinds']))
            try:
                scoped = replace(deck, slides=contexts[concept.id])
                authored = author_unit(concept, contexts[concept.id], scoped, provider, effective,
                    language=deck.language, prompts=prompts, params=params, stages=stages,
                    id_prefix=f'{concept.id}-q', task_id_offset=0,
                    index_offset=unit['bloom_index_offset'],
                    accepted_tasks=(), fixed_plan=None, accepted_plans=(), dedup=dedup)
                if len(authored) != len(unit['slots']):
                    raise InputError('Batch Questioner returned a different number of tasks')
            except Exception as exc:
                safe = exc.message if isinstance(exc, (CoreError, ProviderError)) else type(exc).__name__
                stages.append({'tag': 'budgeted_concept_batch', 'concept_id': concept.id,
                               'error': safe, 'failure_type': type(exc).__name__})
                authored = [AuthoredItem(concept.id, concept.page, None, status='invalid', error=safe)
                            for _ in unit['slots']]
            for slot_id, item in zip(unit['slots'], authored):
                if item.task is not None:
                    local = unit['slots'].index(slot_id)
                    item = replace(item, task=replace(item.task, id=f'{concept.id}-q{local + 1}'))
                items.append(item)
                if on_progress:
                    on_progress(deepcopy(tuple(items)), deepcopy(tuple(stages)))
            continue
        # Draft each preallocated slot separately so accepted siblings are visible
        # before generation, not only during Critic review. Never refill a failure.
        for local_index, kind in enumerate(unit['kinds']):
            slot = next(s for s in allocation['slots'] if s['slot_id'] == unit['slots'][local_index])
            plan = slot.get('plan')
            if plan is not None and not plan['supported']:
                items.append(AuthoredItem(concept.id, concept.page, None, status='flagged',
                    error='Unsupported slot plan: ' + plan['rationale'],
                    history=({'event':'slot_plan','plan':deepcopy(plan)},)))
                if on_progress:
                    on_progress(deepcopy(tuple(items)), deepcopy(tuple(stages)))
                continue
            effective = replace(policy, kinds=(kind,))
            try:
                scoped = replace(deck, slides=contexts[concept.id])
                authored = author_unit(concept, contexts[concept.id], scoped, provider, effective,
                    language=deck.language, prompts=prompts, params=params,
                    stages=stages, id_prefix=f'{concept.id}-q', task_id_offset=local_index,
                    index_offset=unit['bloom_index_offset'] + local_index,
                    accepted_tasks=tuple(i.task for i in items if i.status == 'ok' and i.task is not None)
                        if include_prior_questions else (),
                    fixed_plan=plan, accepted_plans=tuple(accepted_plans), dedup=dedup)
            except Exception as exc:
                safe = exc.message if isinstance(exc, (CoreError, ProviderError)) else type(exc).__name__
                stages.append({'tag': 'budgeted_slot', 'concept_id': concept.id,
                               'slot_id': unit['slots'][local_index],
                               'error': safe, 'failure_type': type(exc).__name__})
                authored = [AuthoredItem(concept.id, concept.page, None, status='error', error=safe)]
            if len(authored) != 1:
                raise InputError('Single-slot authoring returned a different number of outcomes')
            items.extend(authored)
            if plan is not None and authored[0].status == 'ok':
                accepted_plans.append({'task_id': authored[0].task.id, **plan})
            if on_progress:
                on_progress(deepcopy(tuple(items)), deepcopy(tuple(stages)))
    bank = Bank(deck.id, deck.revision, tuple(item.task for item in items if item.status == 'ok' and item.task is not None), policy.sha())
    outcome = AuthoringOutcome(deck.id, deck.revision, policy.sha(), catalog, tuple(items), bank, tuple(stages))
    return BudgetedOutcome(outcome, allocation)


def _author_until_target(deck, catalog, allocation, contexts, provider, policy, *, prompts, params, stages,
                         on_allocation, on_progress, independent_validation, dedup, target,
                         exact_plan_text_check=True):
    """Draft slots in allocation order and stop as soon as `target` tasks are accepted.

    Slot order is one slot per concept first, so stopping early never starves a concept
    of its first slot. Each plan is made just before its slot is drafted, seeing every
    earlier plan, so no planning is spent on slots that are never reached. The bank is
    exactly the accepted tasks: no selection, ranking or truncation happens afterwards.
    Unreached slots are recorded as not drafted, never as failures.
    In verbatim mode a concept whose plan is unsupported (no new question left) is
    exhausted; its later slots pass, in priority rotation, to concepts with material.
    Every reassignment is recorded in the returned allocation.
    """
    if on_allocation:
        on_allocation(deepcopy(allocation))
    # Verbatim mode compares only within the shared-source neighbourhood: a gross repeat
    # (same case, same facts) must cite overlapping pages. This keeps every request
    # bounded by the neighbourhood instead of growing with the whole bank.
    pages = {c.id: {sl.page for sl in contexts[c.id]} for c in catalog.concepts}
    neighbours = {a: {b for b in pages if pages[a] & pages[b]} for a in pages}
    slot_concept = {sl['slot_id']: sl['concept_id'] for sl in allocation['slots']}
    def scoped(cid, concept_of, rows):
        if dedup not in VERBATIM_MODES:
            return rows
        # Planning attempts are diagnostic history, not part of a plan's content.
        return tuple({k: v for k, v in r.items() if k != 'planning_attempts'} if isinstance(r, dict) else r
                     for r in rows if concept_of(r) in neighbours[cid])
    units_by_concept = {u['concept_id']: u for u in allocation['units']}
    priority = [catalog.concept(cid) for cid in allocation['priority_order']]
    drafted = {c.id: 0 for c in catalog.concepts}
    exhausted, reassigned, rotation = [], [], 0
    items, planned, accepted_plans = [], [], []
    for index, slot in enumerate(list(allocation['slots'])):
        if sum(i.status == 'ok' for i in items) >= target:
            break
        if slot['concept_id'] in exhausted:
            # The planner found no new question for that concept: give its slot to the
            # next concept in priority rotation that still has material.
            live = [c for c in priority if c.id not in exhausted]
            if not live:
                break
            target_concept = live[rotation % len(live)]; rotation += 1
            kinds = tuple(target_concept.task_kinds) or (slot['kind'],)
            kind = kinds[drafted[target_concept.id] % len(kinds)]
            slot = {**{k: v for k, v in slot.items() if k != 'plan'}, 'concept_id': target_concept.id, 'kind': kind,
                    'effective_policy_sha': replace(policy, kinds=(kind,)).sha(),
                    'task_id': f'{target_concept.id}-q{drafted[target_concept.id] + 1}',
                    'source_context_pages': [sl.page for sl in contexts[target_concept.id]],
                    'planned_kinds': list(target_concept.task_kinds), 'kind_rationale': target_concept.kind_rationale,
                    'reassigned_from': allocation['slots'][index]['concept_id']}
            allocation['slots'][index] = slot
            slot_concept[slot['slot_id']] = target_concept.id
            reassigned.append({'slot_id': slot['slot_id'], 'from': slot['reassigned_from'], 'to': target_concept.id})
        concept = catalog.concept(slot['concept_id'])
        unit, local_index = units_by_concept[concept.id], drafted[concept.id]
        drafted[concept.id] += 1
        # A reassignment shifts the per-concept counter, so the scheduled id of a later
        # slot can be stale: record the id this slot's task will actually receive.
        actual_id = f'{concept.id}-q{local_index + 1}'
        if slot['task_id'] != actual_id:
            slot['scheduled_task_id'], slot['task_id'] = slot['task_id'], actual_id
        plan = None
        if independent_validation:
            prior = list(scoped(concept.id, lambda r: slot_concept[r['slot_id']], tuple(planned)))
            plan = plan_slot(provider, slot, concept, contexts[concept.id], prior, params=params, dedup=dedup,
                             exact_plan_text_check=exact_plan_text_check)
            slot['plan'] = plan
            planned.append({'slot_id': slot['slot_id'], **plan})
            if not plan['supported']:
                if dedup in VERBATIM_MODES and concept.id not in exhausted:
                    exhausted.append(concept.id)
                items.append(AuthoredItem(concept.id, concept.page, None, status='flagged',
                    error='Unsupported slot plan: ' + plan['rationale'],
                    history=({'event': 'slot_plan', 'plan': deepcopy(plan)},)))
                if on_progress:
                    on_progress(deepcopy(tuple(items)), deepcopy(tuple(stages)))
                continue
        effective = replace(policy, kinds=(slot['kind'],))
        try:
            authored = author_unit(concept, contexts[concept.id], replace(deck, slides=contexts[concept.id]),
                provider, effective, language=deck.language, prompts=prompts, params=params,
                stages=stages, id_prefix=f'{concept.id}-q', task_id_offset=local_index,
                index_offset=unit['bloom_index_offset'] + local_index,
                accepted_tasks=scoped(concept.id, lambda t: t.concept_id,
                    tuple(i.task for i in items if i.status == 'ok' and i.task is not None)),
                fixed_plan=plan, accepted_plans=scoped(concept.id, lambda r: slot_concept[r['slot_id']],
                    tuple(accepted_plans)), dedup=dedup)
        except Exception as exc:
            safe = exc.message if isinstance(exc, (CoreError, ProviderError)) else type(exc).__name__
            stages.append({'tag': 'budgeted_slot', 'concept_id': concept.id, 'slot_id': slot['slot_id'],
                           'error': safe, 'failure_type': type(exc).__name__})
            authored = [AuthoredItem(concept.id, concept.page, None, status='error', error=safe)]
        if len(authored) != 1:
            raise InputError('Single-slot authoring returned a different number of outcomes')
        if authored[0].task is not None and authored[0].task.id != slot['task_id']:
            raise InputError(f"Slot {slot['slot_id']} records task_id {slot['task_id']} but produced {authored[0].task.id}")
        items.extend(authored)
        if plan is not None and authored[0].status == 'ok':
            accepted_plans.append({'task_id': authored[0].task.id, 'slot_id': slot['slot_id'], **plan})
        if on_progress:
            on_progress(deepcopy(tuple(items)), deepcopy(tuple(stages)))
    allocation['exhausted_concepts'] = exhausted
    allocation['reassigned_slots'] = reassigned
    allocation['comparison_scope'] = ('concepts sharing a source page' if dedup in VERBATIM_MODES
                                      else 'all accepted tasks and prior plans')
    allocation['stopping'] = {'rule': 'stop-at-accepted-target-v1', 'accepted_target': target,
                              'candidate_cap': len(allocation['slots']), 'slots_drafted': len(items),
                              'accepted': sum(i.status == 'ok' for i in items)}
    # on_allocation already froze the slots before drafting; the planned, stopped
    # allocation is returned for the caller to persist separately.
    allocation['sha256'] = hashlib.sha256(json.dumps({k: v for k, v in allocation.items() if k != 'sha256'},
                                          sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    bank = Bank(deck.id, deck.revision, tuple(i.task for i in items if i.status == 'ok' and i.task is not None), policy.sha())
    outcome = AuthoringOutcome(deck.id, deck.revision, policy.sha(), catalog, tuple(items), bank, tuple(stages))
    return BudgetedOutcome(outcome, allocation)
