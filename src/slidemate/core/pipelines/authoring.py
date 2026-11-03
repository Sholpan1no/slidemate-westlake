"""Before class: Curator → Questioner ↔ Pedagogy Critic → question bank (paper Section 3.1).

Every design choice comes from an AuthoringPolicy, so the five authoring ablations are flags:
-Catalog skips the Curator and drafts from slide windows; -Evidence drops quotes; -Bloom drops the
target level; -Open asks for multiple choice; -Critic skips review and revision.
"""
from dataclasses import dataclass, replace

from ..agents import critic, curator, questioner
from ..agents.base import JSON_PARAMS, call_json, responses_summary
from ..errors import ModelOutputError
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
    pages = sorted({concept.page, *(e.page for e in concept.evidence)})
    return tuple(deck.slide(p) for p in pages if any(s.page == p for s in deck.slides))


def build_catalog(deck, provider, policy, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None):
    request = curator.build_request(deck, policy, prompts=prompts, params=params)
    catalog, responses = call_json(provider, request, parse=lambda d: curator.parse(d, deck, policy), retries=policy.retries)
    if stages is not None:
        stages.append({'tag': curator.TAG, **responses_summary(responses)})
    return catalog


def _draft(concept, slides, deck, provider, policy, *, language, prompts, params, stages, kinds=None, previous=None, critique=None, index_offset=0, id_prefix='q'):
    request = questioner.build_request(concept, slides, policy, language=language, prompts=prompts, params=params,
                                       previous=previous, critique=critique, kinds=kinds, index_offset=index_offset)
    tasks, responses = call_json(provider, request, retries=policy.retries,
                                 parse=lambda d: questioner.parse(d, concept, deck, policy, kinds=kinds, id_prefix=id_prefix))
    stages.append({'tag': questioner.TAG, **responses_summary(responses), 'revision': previous is not None})
    return tasks


def _review(task, concept, slides, provider, policy, *, language, prompts, params, stages):
    request = critic.build_request(task, concept, slides, language=language, prompts=prompts, params=params,
                                   use_images=policy.use_images, max_images=policy.max_images)
    verdict, responses = call_json(provider, request, parse=critic.parse, retries=policy.retries)
    stages.append({'tag': critic.TAG, **responses_summary(responses), 'passed': verdict.passed})
    return verdict


def author_unit(concept, slides, deck, provider, policy, *, language, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=None, id_prefix='q', index_offset=0):
    """Draft the policy's question kinds for one concept (or slide window), then critique and revise each."""
    stages = stages if stages is not None else []
    page = concept.page if concept else slides[0].page
    try:
        drafts = _draft(concept, slides, deck, provider, policy, language=language, prompts=prompts, params=params,
                        stages=stages, id_prefix=id_prefix, index_offset=index_offset)
    except ModelOutputError as exc:
        return [AuthoredItem(concept.id if concept else None, page, None, status='invalid', error=exc.message)]
    items = []
    for task in drafts:
        verdicts, rounds, current, status = [], 0, task, 'ok'
        if policy.critic_enabled:
            for round_index in range(policy.critic_max_rounds + 1):
                verdict = _review(current, concept, slides, provider, policy, language=language, prompts=prompts, params=params, stages=stages)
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
