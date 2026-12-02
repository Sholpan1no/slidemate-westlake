"""Before class: Curator → Questioner ↔ Pedagogy Critic → question bank (paper Section 3.1).

Every design choice comes from an AuthoringPolicy, so the five authoring ablations are flags:
-Catalog skips the Curator and drafts from slide windows; -Evidence drops quotes; -Bloom drops the
target level; -Open asks for multiple choice; -Critic skips review and revision.
"""
from dataclasses import dataclass, replace

from ..agents import critic, curator, questioner
from ..agents.base import JSON_PARAMS, call_json_staged
from ..errors import InputError, ModelOutputError
from ..prompts import DEFAULT_PROMPTS
from ..types import AuthoredItem, Bank, Catalog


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
    """The concept's page plus every page it cites, in order."""
    return deck.slides_for_pages([concept.page, *(e.page for e in concept.evidence)])


def build_catalog(deck, provider, policy, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None, repair_feedback=False):
    request = curator.build_request(deck, policy, prompts=prompts, params=params)
    return call_json_staged(provider, request, stages, parse=lambda d: curator.parse(d, deck, policy),
                            retries=policy.retries, repair_feedback=repair_feedback)


def _draft(concept, slides, deck, provider, policy, *, language, prompts, params, stages, kinds=None, previous=None, critique=None, index_offset=0, id_prefix='q', repair_feedback=False):
    request = questioner.build_request(concept, slides, policy, language=language, prompts=prompts, params=params,
                                       previous=previous, critique=critique, kinds=kinds, index_offset=index_offset)
    return call_json_staged(provider, request, stages, retries=policy.retries, repair_feedback=repair_feedback, note={'revision': previous is not None},
                            parse=lambda d: questioner.parse(d, concept, replace(deck, slides=tuple(slides)), policy, kinds=kinds, id_prefix=id_prefix))


def _review(task, concept, slides, provider, policy, *, language, prompts, params, stages, repair_feedback=False):
    request = critic.build_request(task, concept, slides, language=language, prompts=prompts, params=params,
                                   use_images=policy.use_images, max_images=policy.max_images)
    return call_json_staged(provider, request, stages, parse=critic.parse, retries=policy.retries,
                            repair_feedback=repair_feedback, note=lambda v: {'passed': v.passed})


def author_unit(concept, slides, deck, provider, policy, *, language, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None, id_prefix='q', index_offset=0, repair_feedback=False):
    """Draft the policy's question kinds for one concept (or slide window), then critique and revise each."""
    stages = stages if stages is not None else []
    page = concept.page if concept else slides[0].page
    try:
        drafts = _draft(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                        stages=stages, id_prefix=id_prefix, index_offset=index_offset, repair_feedback=repair_feedback)
    except ModelOutputError as exc:
        return [AuthoredItem(concept.id if concept else None, page, None, status='invalid', error=exc.message)]
    items = []
    for task in drafts:
        verdicts, rounds, current, status = [], 0, task, 'ok'
        if policy.critic_enabled:
            for round_index in range(policy.critic_max_rounds + 1):
                try:
                    verdict = _review(current, concept, slides, provider, policy, language=language, prompts=prompts,
                                      params=params, stages=stages, repair_feedback=repair_feedback)
                except ModelOutputError as exc:
                    current = replace(current, flagged=True, critique=f'Critic output invalid: {exc.message}')
                    status = 'flagged'
                    break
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
                                     index_offset=index_offset + len(items), id_prefix=id_prefix, repair_feedback=repair_feedback)
                except ModelOutputError as exc:
                    current = replace(current, flagged=True, critique=f'{verdict.feedback} [revision failed: {exc.message}]')
                    status = 'flagged'
                    break
                current = replace(revised[0], id=current.id)
                rounds += 1
        items.append(AuthoredItem(concept.id if concept else None, current.page or page, current, tuple(verdicts), rounds, status))
    return items


def author_deck(deck, provider, policy, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, catalog=None, language=None, on_item=None):
    """Run the whole authoring phase for one deck and return the bank plus provenance."""
    language = language or deck.language
    if not deck.slides:
        raise InputError('The lecture contains no slides.')
    if catalog is not None and (catalog.deck_id, catalog.revision) != (deck.id, deck.revision):
        raise InputError('The catalog belongs to a different lecture revision.')
    stages, items = [], []
    if policy.use_catalog:
        catalog = catalog or build_catalog(deck, provider, policy, prompts=prompts, params=params, stages=stages)
        units = [(c, concept_slides(deck, c) or (deck.slides[0],)) for c in catalog.concepts]
    else:
        catalog = None
        units = [(None, window) for window in slide_windows(deck, policy.max_concepts)]
    for unit_index, (concept, slides) in enumerate(units):
        prefix = f'{concept.id}-q' if concept else f'w{unit_index + 1}-q'
        for item in author_unit(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                                stages=stages, id_prefix=prefix, index_offset=unit_index * len(policy.kinds)):
            items.append(item)
            if on_item:
                on_item(item)
    bank = Bank(deck_id=deck.id, revision=deck.revision, policy_sha=policy.sha(),
                tasks=tuple(i.task for i in items if i.task is not None))
    return AuthoringOutcome(deck.id, deck.revision, policy.sha(), catalog, tuple(items), bank, tuple(stages))
