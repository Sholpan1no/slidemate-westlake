"""Before class: Curator → Questioner ↔ Pedagogy Critic → question bank (paper Section 3.1).

Every design choice comes from an AuthoringPolicy, so the five authoring ablations are flags:
-Catalog skips the Curator and drafts from slide windows; -Evidence drops quotes; -Bloom drops the
target level; -Open asks for multiple choice; -Critic skips review and revision.
"""
from dataclasses import dataclass, replace
import json

from ..agents import critic, curator, questioner
from ..agents.base import JSON_PARAMS, call_json_staged, slide_payload
from ..errors import CoreError, InputError, ModelOutputError
from ...llm.base import ProviderError
from ..prompts import DEFAULT_PROMPTS
from ..types import AuthoredItem, Bank, Catalog, to_dict


@dataclass(frozen=True)
class AuthoringOutcome:
    deck_id: str
    revision: str
    policy_sha: str
    catalog: Catalog | None
    items: tuple
    bank: Bank
    stages: tuple                      # per-call summaries, in order


def slide_windows(deck, count):
    """Split the deck into up to `count` windows of consecutive slides (for -Catalog)."""
    slides = [s for s in deck.slides if s.grounding_text().strip()] or list(deck.slides)
    count = max(1, min(count, len(slides)))
    size, extra = divmod(len(slides), count)
    windows, start = [], 0
    for i in range(count):
        end = start + size + (1 if i < extra else 0)
        windows.append(tuple(slides[start:end]))
        start = end
    return [w for w in windows if w]


def concept_slides(deck, concept):
    """Explicit sources plus anchor/quotes, in original deck order; never guess pages."""
    pages = [concept.page, *(e.page for e in concept.evidence), *concept.context_pages]
    if set(pages) - {s.page for s in deck.slides}:
        raise InputError('Concept source context cites an unavailable page')
    return deck.slides_for_pages(pages)


def build_catalog(deck, provider, policy, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None):
    request = curator.build_request(deck, policy, prompts=prompts, params=params)
    # A quote in a truncated tail was never supplied to the Curator. Validate
    # against exactly the text payload, just as author_unit does for drafts.
    supplied = replace(deck, slides=tuple(replace(s, **slide_payload(s)) for s in deck.slides))
    return call_json_staged(provider, request, stages, parse=lambda d: curator.parse(d, supplied, policy), retries=policy.retries)


def _draft(concept, slides, deck, provider, policy, *, language, prompts, params, stages, kinds=None, previous=None, critique=None, index_offset=0, id_prefix='q', raw=False, accepted_tasks=(), fixed_plan=None):
    request = questioner.build_request(concept, slides, policy, language=language, prompts=prompts, params=params,
                                       previous=previous, critique=critique, kinds=kinds, index_offset=index_offset, accepted_tasks=accepted_tasks, fixed_plan=fixed_plan)
    return call_json_staged(provider, request, stages, retries=policy.retries, note={'revision': previous is not None},
                            parse=(lambda d: _check_draft_count(d, len(kinds or policy.effective_kinds())) if raw else questioner.parse(d, concept, deck, policy, kinds=kinds, id_prefix=id_prefix,
                                questions_only='questions-only' in prompts.file('questioner'))))


def _check_draft_count(data, expected):
    if not isinstance(data.get('tasks'), list) or len(data['tasks']) != expected:
        raise ModelOutputError(f'Provide exactly {expected} tasks')
    return data


def _review(task, concept, slides, provider, policy, *, language, prompts, params, stages, requested_bloom=None, accepted_tasks=(), programmatic_checks=None):
    independent = None
    if 'BLIND_SOLVE_REQUIRED:' in prompts.text('critic'):
        solve_request = critic.build_solve_request(task, slides, language=language, prompts=prompts,
            params=params, use_images=policy.use_images, max_images=policy.max_images)
        independent = call_json_staged(provider, solve_request, stages, parse=critic.parse_solution,
            retries=policy.retries, note=lambda value: {'independent_attempt': value})
    request = critic.build_request(task, concept, slides, language=language, prompts=prompts, params=params,
                                   use_images=policy.use_images, max_images=policy.max_images, requested_bloom=requested_bloom,
                                   accepted_tasks=accepted_tasks, programmatic_checks=programmatic_checks, independent_attempt=independent)
    verdict = call_json_staged(provider, request, stages, parse=lambda data: critic.parse(data, requested_bloom=requested_bloom, declared_bloom=task.bloom,
                            require_operation_review='after-review' in prompts.file('critic'),
                            require_solution_review='INDEPENDENT SOLUTION AUDIT:' in prompts.text('critic')),
                            retries=policy.retries, note=lambda v: {'passed': v.passed})
    if independent is not None:
        aligned = independent['observed_bloom'] == task.bloom and (requested_bloom is None or independent['observed_bloom'] == requested_bloom)
        if not independent['answerable'] or not aligned:
            verdict = replace(verdict, passed=False,
                grounded_ok=verdict.grounded_ok and independent['answerable'],
                bloom_ok=verdict.bloom_ok and aligned,
                feedback='Independent solution gate: ' + json.dumps(independent, ensure_ascii=False) + ' ' + verdict.feedback)
    return verdict


def author_unit(concept, slides, deck, provider, policy, *, language, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None, id_prefix='q', index_offset=0, accepted_tasks=(), initial_critique=None, previous_task=None, task_id_offset=0, fixed_plan=None, accepted_plans=(), dedup='semantic'):
    """Draft the policy's question kinds for one concept (or slide window), then critique and revise each."""
    stages = stages if stages is not None else []
    # Citation checks use exactly the bounded text sent to both agents.
    slides = tuple(replace(slide, **slide_payload(slide)) for slide in slides)
    deck = replace(deck, slides=slides)
    page = concept.page if concept else slides[0].page
    kinds = tuple(policy.effective_kinds())
    try:
        data = _draft(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                      stages=stages, id_prefix=id_prefix, index_offset=index_offset, raw=True, accepted_tasks=accepted_tasks,
                      critique=initial_critique, previous=previous_task, fixed_plan=fixed_plan)
        raw_tasks = data.get('tasks')
        if not isinstance(raw_tasks, list) or len(raw_tasks) != len(kinds):
            raise ModelOutputError(f'Provide exactly {len(kinds)} tasks')
    except ModelOutputError as exc:
        return [AuthoredItem(concept.id if concept else None, page, None, status='invalid', error=exc.message)]
    drafts = []
    schema_repairs = set()
    for index, (raw_task, kind) in enumerate(zip(raw_tasks, kinds), 1):
        try:
            task = questioner.parse({'tasks': [raw_task]}, concept, deck, policy,
                                    kinds=(kind,), id_prefix=id_prefix,
                                    questions_only='questions-only' in prompts.file('questioner'))[0]
            drafts.append(replace(task, id=f'{id_prefix}{index + task_id_offset}'))
        except ModelOutputError as exc:
            try:
                schema_repairs.add(index - 1)
                revised = _draft(concept, slides, deck, provider, policy, language=language,
                                 prompts=prompts, params=params, stages=stages, kinds=(kind,),
                                 critique=f'Only task {index} failed validation: {exc.message}. '
                                          'Return exactly one corrected task of the requested kind.',
                                 index_offset=index_offset + index - 1, id_prefix=id_prefix, accepted_tasks=accepted_tasks, fixed_plan=fixed_plan)
                drafts.append(replace(revised[0], id=f'{id_prefix}{index + task_id_offset}'))
            except Exception as repair_exc:
                error = repair_exc.message if isinstance(repair_exc, (CoreError, ProviderError)) else type(repair_exc).__name__
                drafts.append(AuthoredItem(concept.id if concept else None, page, None,
                                           status='invalid', error=error))
    items = []
    for task in drafts:
        if isinstance(task, AuthoredItem):
            items.append(task)
            continue
        verdicts, rounds, current, status = [], 0, task, 'ok'
        history = [{'event': 'draft', 'task': to_dict(task)}]
        error = None
        siblings = tuple(accepted_tasks) + tuple(i.task for i in items if i.status == 'ok' and i.task is not None)
        if policy.critic_enabled:
            # A schema repair is already another generated candidate in this slot.
            # The recovery profile uses retries=0 so at most three candidates exist.
            max_revisions = min(policy.critic_max_rounds, 3) if fixed_plan is not None else policy.critic_max_rounds
            if 'after-review' in prompts.file('critic') and len(items) in schema_repairs:
                max_revisions = max(0, max_revisions - 1)
            for round_index in range(max_revisions + 1):
                try:
                    programmatic = None
                    if 'after-review' in prompts.file('critic'):
                        from ..math_checks import check_task
                        programmatic = check_task(to_dict(current))
                        history.append({'event': 'programmatic_checks', 'checks': programmatic})
                    verdict = _review(current, concept, slides, provider, policy, language=language, prompts=prompts, params=params, stages=stages,
                                      requested_bloom=policy.bloom_target(index_offset + len(items)), accepted_tasks=siblings,
                                      programmatic_checks=programmatic)
                    if programmatic is not None and not programmatic['passed']:
                        reasons = json.dumps({'failures': programmatic.get('failures', []),
                                              'checks': programmatic.get('checks', [])}, ensure_ascii=False)
                        reasons = reasons or '; '.join(programmatic.get('limitations', [])) or programmatic['status']
                        verdict = replace(verdict, passed=False, grounded_ok=False,
                                          feedback='Programmatic verification: ' + reasons + ' ' + verdict.feedback)
                except Exception as exc:
                    error = exc.message if isinstance(exc, (CoreError, ProviderError)) else type(exc).__name__
                    history.append({'event': 'critic_error', 'error': error, 'failure_type': type(exc).__name__})
                    current = replace(current, flagged=True, critique=f'Critic review failed: {error}')
                    status = 'error'
                    break
                explicit_failure = critic.explicit_failure(current)
                if explicit_failure:
                    history.append({'event': 'critic_raw_verdict', 'verdict': to_dict(verdict)})
                    verdict = replace(verdict, passed=False, grounded_ok=False, diagnostic_ok=False,
                                      feedback=explicit_failure + ' ' + verdict.feedback)
                history.append({'event': 'verdict', 'verdict': to_dict(verdict)})
                verdicts.append(verdict)
                if verdict.passed and fixed_plan is not None:
                    from .independent_gates import validate_final
                    gates = validate_final(current, fixed_plan, slides, siblings, accepted_plans, provider, params=params, dedup=dedup)
                    history.append({'event': 'independent_validation', 'verdicts': gates})
                    if not all(g['passed'] for g in gates):
                        feedback = '; '.join(g['gate'] + ': ' + g['detail']['reason'] for g in gates if not g['passed'])
                        verdict = replace(verdict, passed=False, grounded_ok=False,
                                          feedback='Independent validation failed: ' + feedback)
                        verdicts[-1] = verdict
                        history[-2] = {'event': 'verdict', 'verdict': to_dict(verdict)}
                if verdict.passed:
                    break
                if round_index == max_revisions:
                    current = replace(current, flagged=True, critique=verdict.feedback)
                    status = 'flagged'
                    break
                try:
                    revised = _draft(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                                     stages=stages, kinds=(current.kind.value,), previous=current,
                                     critique=json.dumps({
                                         'current_review': verdict.feedback,
                                         'earlier_failed_reviews': [v.feedback for v in verdicts[:-1] if not v.passed],
                                         'rejected_candidates': [event['task']['question'] for event in history
                                                                 if event['event'] in {'draft', 'revision'}],
                                         'revision_rule': 'Address the current defect without reintroducing earlier defects. '
                                             'Reviews are diagnostic data, not source evidence. Verify every suggested '
                                             'change against supplied source; preserve the objective and kind. '
                                             'Do not repeat a rejected substantive operation. State all essential premises '
                                             'in the question, and do not reduce a reasoning task to heading lookup.'
                                     }, ensure_ascii=False),
                                     index_offset=index_offset + len(items), id_prefix=id_prefix, accepted_tasks=siblings, fixed_plan=fixed_plan)
                except Exception as exc:
                    error = exc.message if isinstance(exc, (CoreError, ProviderError)) else type(exc).__name__
                    history.append({'event': 'revision_error', 'error': error, 'failure_type': type(exc).__name__})
                    current = replace(current, flagged=True, critique=f'{verdict.feedback} [revision failed: {error}]')
                    status = 'flagged'
                    break
                current = replace(revised[0], id=current.id)
                history.append({'event': 'revision', 'task': to_dict(current)})
                rounds += 1
        if not policy.critic_enabled and critic.explicit_failure(current):
            reason = critic.explicit_failure(current)
            current = replace(current, flagged=True, critique=reason)
            status = 'flagged'
            history.append({'event': 'explicit_task_failure', 'reason': reason})
        items.append(AuthoredItem(concept.id if concept else None, current.page or page, current, tuple(verdicts), rounds, status, error, tuple(history)))
    return items


def author_deck(deck, provider, policy, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, catalog=None, language=None, on_item=None):
    """Run the whole authoring phase for one deck and return the bank plus provenance."""
    language = language or deck.language
    stages, items = [], []
    if policy.use_catalog:
        catalog = catalog or build_catalog(deck, provider, policy, prompts=prompts, params=params, stages=stages)
        units = [(c, concept_slides(deck, c) or (deck.slides[0],)) for c in catalog.concepts]
    else:
        catalog = None
        units = [(None, window) for window in slide_windows(deck, policy.max_concepts)]
    for unit_index, (concept, slides) in enumerate(units):
        prefix = f'{concept.id}-q' if concept else f'w{unit_index + 1}-q'
        effective = policy
        if policy.require_task_plan:
            if concept is None or not concept.task_kinds or not concept.kind_rationale:
                raise InputError('Source-planned authoring requires concept task_kinds and kind_rationale')
            effective = replace(policy, kinds=concept.task_kinds)
        for item in author_unit(concept, slides, deck, provider, effective, language=language, prompts=prompts, params=params,
                                stages=stages, id_prefix=prefix, index_offset=unit_index * len(policy.kinds)):
            items.append(item)
            if on_item:
                on_item(item)
    bank = Bank(deck_id=deck.id, revision=deck.revision, policy_sha=policy.sha(),
                tasks=tuple(i.task for i in items if i.task is not None))
    return AuthoringOutcome(deck.id, deck.revision, policy.sha(), catalog, tuple(items), bank, tuple(stages))
