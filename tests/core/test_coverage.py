import copy
import json
from pathlib import Path
import unittest

from slidemate.core.coverage import coverage_report, lecture_fingerprint, validate_inventory
from slidemate.core.errors import InputError
from slidemate.core.ingest import read_deck
from slidemate.core.types import Catalog, Concept, Deck, Evidence, Slide

ROOT = Path(__file__).resolve().parents[2]


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.deck = Deck('lecture', 'rev', 'Lecture', 'en', (
            Slide(2, 'Overview', 'A and B'), Slide(5, 'American Revolution', 'Rebellion'),
            Slide(8, 'Other', 'Other source')))
        self.inventory = {'schema_version': 'slidemate.lecture-inventory.v1',
            'deck_id': 'lecture', 'lecture_sha256': lecture_fingerprint(self.deck),
            'independently_reviewed': False,
            'sections': [{'id': str(s.page), 'pages': [s.page], 'rationale': 'Source review',
                'source_limitations': 'Text only', 'anchors': [{'page': s.page, 'quote': s.text}]}
                for s in self.deck.slides]}
        self.catalog = Catalog('lecture', 'rev', (Concept('c1', 'Overview', 'A and B', 2,
            (Evidence(2, 'A and B'),), 'Compare A and B'),))
        self.allocation = {'slots': [{'slot_id': 'q01', 'concept_id': 'c1', 'source_context_pages': [2]}]}

    def test_catalog_coverage_does_not_hide_missing_american_section(self):
        report = coverage_report(self.deck, self.catalog, self.allocation, self.inventory)
        self.assertTrue(report['catalog_coverage']['all_catalog_concepts_allocated'])
        self.assertIn('5', report['missing_source_contact_section_ids'])
        self.assertEqual(report['lecture_coverage_status'], 'provisional')
        self.assertIsNone(report['set_level_assessment']['Cov'])

    def test_broad_context_never_proves_objective_coverage(self):
        self.allocation['slots'][0]['source_context_pages'] = [2, 5, 8]
        report = coverage_report(self.deck, self.catalog, self.allocation, self.inventory)
        section = report['sections'][1]
        self.assertEqual(section['source_contact'], 'present')
        self.assertEqual(section['catalog_evidence_concept_ids'], [])
        self.assertEqual(section['substantive_goal_coverage'], 'pending_independent_review')

    def test_no_quality_or_status_based_selection(self):
        before = coverage_report(self.deck, self.catalog, self.allocation, self.inventory)
        self.allocation['slots'][0].update(status='error', quality=0, critic_passed=False)
        self.assertEqual(before, coverage_report(self.deck, self.catalog, self.allocation, self.inventory))

    def test_rejects_missing_pages_duplicate_pages_bad_quotes_and_stale_hash(self):
        for mutation in ('missing', 'duplicate', 'quote', 'hash'):
            inv = copy.deepcopy(self.inventory)
            if mutation == 'missing': inv['sections'].pop()
            if mutation == 'duplicate': inv['sections'][1]['pages'].append(2)
            if mutation == 'quote': inv['sections'][0]['anchors'][0]['quote'] = 'Unseen claim'
            if mutation == 'hash': inv['lecture_sha256'] = 'stale'
            with self.subTest(mutation=mutation), self.assertRaises(InputError):
                validate_inventory(self.deck, inv)

    def test_inventory_accounts_for_actual_pilot_lecture(self):
        path = ROOT / 'data/lectures/mit_21h009_atlantic_revolutions/deck.json'
        if not path.exists(): self.skipTest('Local pilot lecture not distributed')
        deck = read_deck(path)
        inv = json.loads((ROOT / 'experiments/configs/atlantic_revolutions_inventory_v1.json').read_text())
        validate_inventory(deck, inv)
        section = next(s for s in inv['sections'] if s['id'] == 'american_revolution')
        self.assertEqual(section['pages'], [5, 6, 7, 8])
        self.assertFalse(inv['independently_reviewed'])
