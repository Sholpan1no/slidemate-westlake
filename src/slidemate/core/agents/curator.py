"""Curator: lecture → concept catalog with verified evidence quotes (paper Section 3.1)."""
from ..errors import InputError, ModelOutputError
from ..types import Catalog, Concept, Evidence
from ..validation import model_field, optional_model_field, quote_in
from .base import JSON_PARAMS, json_request, slides_payload

TAG = 'curator'


def build_request(deck, policy, *, prompts, params=JSON_PARAMS):
    if deck.text_budget() > policy.max_text_chars:
        raise InputError(f'Deck text exceeds {policy.max_text_chars} characters; split the lecture')
    data = {'deck': {'id': deck.id, 'title': deck.title, 'language': deck.language},
            'slides': slides_payload(deck.slides), 'max_concepts': policy.max_concepts,
            'evidence': policy.evidence_spans}
    return json_request(prompts.text('curator'), data, tag=TAG, params=params)


def parse_evidence(items, deck, *, required, what='evidence'):
    """Verbatim-quote check: every quote must occur on the cited page's text, notes or transcript."""
    if items in (None, ''):
        items = []
    if not isinstance(items, list) or len(items) > 3:
        raise ModelOutputError(f'Provide 0-3 {what} spans')
    pages = {s.page: s for s in deck.slides}
    out = []
    for item in items:
        if not isinstance(item, dict) or item.get('page') not in pages:
            raise ModelOutputError(f'{what} cites a page that does not exist')
        quote = model_field(item.get('quote'), 1200, what='quote')
        if not quote_in(quote, pages[item['page']].grounding_text()):
            raise ModelOutputError(f'{what} quote must occur verbatim on the cited page')
        out.append(Evidence(int(item['page']), quote))
    if required and not out:
        raise ModelOutputError(f'At least one {what} span is required')
    return tuple(out)


def parse(data, deck, policy):
    concepts = data.get('concepts')
    if not isinstance(concepts, list) or not 1 <= len(concepts) <= max(policy.max_concepts, 1):
        raise ModelOutputError(f'Provide 1-{policy.max_concepts} concepts')
    pages = {s.page for s in deck.slides}
    out, seen = [], set()
    for index, item in enumerate(concepts, 1):
        if not isinstance(item, dict):
            raise ModelOutputError('Invalid concept')
        cid = optional_model_field(item.get('id'), 40, what='concept id') or f'c{index}'
        if cid in seen:
            raise ModelOutputError('Duplicate concept id')
        seen.add(cid)
        if item.get('page') not in pages:
            raise ModelOutputError('Concept cites a page that does not exist')
        evidence = parse_evidence(item.get('evidence'), deck, required=policy.evidence_spans, what='concept evidence') if policy.evidence_spans else ()
        out.append(Concept(id=cid, title=model_field(item.get('title'), 150, what='title'),
                           definition=model_field(item.get('definition'), 800, what='definition'),
                           page=int(item['page']), evidence=evidence,
                           objective=optional_model_field(item.get('objective'), 500, what='objective')))
    return Catalog(deck_id=deck.id, revision=deck.revision, concepts=tuple(out))
