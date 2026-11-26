"""Source inventory contact audit; deliberately not a semantic coverage score.

The inventory is frozen independently of generated question quality. Page contact
is necessary evidence for review, never proof that a section's goals were assessed.
"""
import hashlib
import json

from .errors import InputError


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def lecture_fingerprint(deck):
    """Pin all available text, original page numbers and titles, not image contents."""
    return _hash({'id': deck.id, 'revision': deck.revision, 'slides': [
        {'page': s.page, 'title': s.title, 'text': s.text,
         'notes': s.notes, 'transcript': s.transcript} for s in deck.slides]})


def validate_inventory(deck, inventory):
    if inventory.get('schema_version') != 'slidemate.lecture-inventory.v1':
        raise InputError('Unsupported lecture inventory schema')
    if inventory.get('deck_id') != deck.id or inventory.get('lecture_sha256') != lecture_fingerprint(deck):
        raise InputError('Lecture inventory does not match the supplied lecture text')
    sections = inventory.get('sections', [])
    if not sections or len({s['id'] for s in sections}) != len(sections):
        raise InputError('Inventory needs distinct sections')
    known_pages = {s.page for s in deck.slides}
    seen = []
    for section in sections:
        pages = section.get('pages', [])
        if not pages or any(type(p) is not int or p not in known_pages for p in pages):
            raise InputError('Inventory section needs original integer page numbers')
        if not section.get('rationale') or not section.get('source_limitations'):
            raise InputError('Inventory sections need source rationale and limitations')
        seen.extend(pages)
        for anchor in section.get('anchors', []):
            if anchor['page'] not in pages or not anchor['quote'].strip() or anchor['quote'] not in deck.slide(anchor['page']).grounding_text():
                raise InputError('Inventory anchor must quote the section source verbatim')
    if len(seen) != len(set(seen)) or set(seen) != known_pages:
        raise InputError('Inventory must account for every lecture page exactly once')
    if inventory.get('independently_reviewed') and not inventory.get('reviewer'):
        raise InputError('An independently reviewed inventory must identify its reviewer')
    return inventory


def coverage_report(deck, catalog, allocation, inventory):
    """Audit every planned slot without reading task quality or critic acceptance."""
    validate_inventory(deck, inventory)
    if catalog.deck_id != deck.id or catalog.revision != deck.revision:
        raise InputError('Catalog does not match coverage lecture')
    slots = allocation['slots']
    known = {c.id for c in catalog.concepts}
    if any(s['concept_id'] not in known for s in slots):
        raise InputError('Coverage allocation references an unknown concept')
    pages = {s.page for s in deck.slides}
    if any(not set(s['source_context_pages']) <= pages for s in slots):
        raise InputError('Coverage allocation references an unknown page')
    allocated = {s['concept_id'] for s in slots}
    sections = []
    for section in inventory['sections']:
        section_pages = set(section['pages'])
        contacts = [s for s in slots if section_pages.intersection(s['source_context_pages'])]
        evidenced = [c for c in catalog.concepts if any(e.page in section_pages for e in c.evidence)]
        sections.append({**section,
            'context_slot_ids': [s['slot_id'] for s in contacts],
            'context_pages_supplied': sorted({p for s in contacts for p in s['source_context_pages'] if p in section_pages}),
            'catalog_evidence_concept_ids': [c.id for c in evidenced],
            'catalog_objectives_for_review': [{'concept_id': c.id, 'objective': c.objective} for c in evidenced],
            'source_contact': 'present' if contacts else 'missing',
            'source_contact_reason': ('At least one planned slot includes section pages; this is not proof of assessment.' if contacts else 'No planned slot supplies any page in this section; no replacement selected by question quality.'),
            'substantive_goal_coverage': 'pending_independent_review' if contacts else 'not_demonstrated',
            'independent_review_notes': None})
    return {'schema_version': 'slidemate.coverage.v1',
        'lecture_sha256': lecture_fingerprint(deck), 'inventory_sha256': _hash(inventory),
        'lecture_coverage_status': 'provisional' if not inventory.get('independently_reviewed') else 'requires_question_set_review',
        'inventory_independently_reviewed': bool(inventory.get('independently_reviewed')),
        'catalog_coverage': {'allocated_concept_ids': sorted(allocated),
                             'missing_concept_ids': sorted(known - allocated),
                             'all_catalog_concepts_allocated': known == allocated},
        'sections': sections,
        'missing_source_contact_section_ids': [s['id'] for s in sections if s['source_contact'] == 'missing'],
        'quality_selection': False,
        'limitations': ['Source-page contact and equal concept counts do not establish substantive lecture coverage.',
                       'All planned slots count, including failed and flagged outcomes; independent review must assess their actual coverage.',
                       'A text-only inventory does not establish the content of unseen images; image-dependent sections remain unresolved.'],
        'set_level_assessment': {'Cov': None, 'NonRed': None, 'reviewer': None}}
