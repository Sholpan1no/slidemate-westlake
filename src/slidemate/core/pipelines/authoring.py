"""Before class: Curator → Questioner ↔ Pedagogy Critic → question bank (paper Section 3.1).

Every design choice comes from an AuthoringPolicy, so the five authoring ablations are flags:
-Catalog skips the Curator and drafts from slide windows; -Evidence drops quotes; -Bloom drops the
target level; -Open asks for multiple choice; -Critic skips review and revision.
"""
from dataclasses import dataclass, replace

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
    return call_json_staged(provider, request, stages, parse=lambda d: curator.parse(d, deck, policy), retries=policy.retries)


def _draft(concept, slides, deck, provider, policy, *, language, prompts, params, stages, kinds=None, previous=None, critique=None, index_offset=0, id_prefix='q'):
    request = questioner.build_request(concept, slides, policy, language=language, prompts=prompts, params=params,
                                       previous=previous, critique=critique, kinds=kinds, index_offset=index_offset)
    return call_json_staged(provider, request, stages, retries=policy.retries, note={'revision': previous is not None},
                            parse=lambda d: questioner.parse(d, concept, deck, policy, kinds=kinds, id_prefix=id_prefix))


def _review(task, concept, slides, provider, policy, *, language, prompts, params, stages):
    request = critic.build_request(task, concept, slides, language=language, prompts=prompts, params=params,
                                   use_images=policy.use_images, max_images=policy.max_images)
    return call_json_staged(provider, request, stages, parse=critic.parse, retries=policy.retries, note=lambda v: {'passed': v.passed})


def author_unit(concept, slides, deck, provider, policy, *, language, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None, id_prefix='q', index_offset=0):
    """Draft the policy's question kinds for one concept (or slide window), then critique and revise each."""
    stages = stages if stages is not None else []
    # Citation checks use exactly the bounded text sent to both agents.
    slides = tuple(replace(slide, **slide_payload(slide)) for slide in slides)
    deck = replace(deck, slides=slides)
    page = concept.page if concept else slides[0].page
    try:
        drafts = _draft(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                        stages=stages, id_prefix=id_prefix, index_offset=index_offset)
    except ModelOutputError as exc:
        return [AuthoredItem(concept.id if concept else None, page, None, status='invalid', error=exc.message)]
    items = []
    for task in drafts:
        verdicts, rounds, current, status = [], 0, task, 'ok'
        history = [{'event': 'draft', 'task': to_dict(task)}]
        error = None
        if policy.critic_enabled:
            for round_index in range(policy.critic_max_rounds + 1):
                try:
                    verdict = _review(current, concept, slides, provider, policy, language=language, prompts=prompts, params=params, stages=stages)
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
                if verdict.passed:
                    break
                if round_index == policy.critic_max_rounds:
                    current = replace(current, flagged=True, critique=verdict.feedback)
                    status = 'flagged'
                    break
                try:
                    revised = _draft(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                                     stages=stages, kinds=(current.kind.value,), previous=current, critique=verdict.feedback,
                                     index_offset=index_offset + len(items), id_prefix=id_prefix)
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
