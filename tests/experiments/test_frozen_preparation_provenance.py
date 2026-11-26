import importlib.util
import json
import unittest
from pathlib import Path

from slidemate.experiments.pairing import freeze, validate_bundle
from slidemate.experiments.frozen_judging import _expected


ROOT = Path(__file__).parents[2]
PREP = ROOT / 'tools/prepare_frozen_five_lectures.py'


def load_preparation_module():
    spec = importlib.util.spec_from_file_location('prepare_frozen_five_lectures', PREP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FrozenPreparationProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.module = load_preparation_module()
        self.source = json.loads((ROOT / 'tests/fixtures/frozen_preference/bundle.json').read_text())
        # Simulate the historical run-level acquisition IDs without private results.
        for candidate in self.source['candidates']:
            candidate['provenance']['acquisition_id'] = 'fictional-shared-run'

    @staticmethod
    def pair_membership(bundle):
        return [(p['opponent'], p['lecture_id'], p['goal_id'], p['a']['candidate_id'], p['b']['candidate_id'], p['selection_seed']) for p in bundle['pairs']]

    def test_normalized_bundle_validates_without_changing_content_or_pairs(self):
        candidates, changes = self.module.normalize_acquisition_provenance(self.source['candidates'])
        corrected = freeze(self.source['inventory'], candidates, self.source['mappings'], self.source['protocol'])
        self.assertTrue(validate_bundle(corrected))
        self.assertEqual(len(changes), len(self.source['candidates']))
        self.assertEqual(len(corrected['candidates']), len(self.source['candidates']))
        self.assertEqual(
            [(r['candidate_id'], r['content_hash'], r['content']) for r in corrected['candidates']],
            [(r['candidate_id'], r['content_hash'], r['content']) for r in self.source['candidates']],
        )
        self.assertEqual(self.pair_membership(corrected), self.pair_membership(self.source))
        self.assertEqual(len(corrected['pairs']), len(self.source['pairs']))
        old_assignments = []
        for pair in self.source['pairs']:
            for judge in ('primary', 'secondary'):
                for order in ('ab', 'ba'):
                    meta, payload = _expected(self.source, pair, judge, order)
                    old_assignments.append({**meta, 'payload': payload})
        new_assignments = []
        for pair in corrected['pairs']:
            for judge in ('primary', 'secondary'):
                for order in ('ab', 'ba'):
                    meta, payload = _expected(corrected, pair, judge, order)
                    new_assignments.append({**meta, 'payload': payload})
        fields = ('judge', 'order', 'model', 'context_hash', 'a_hash', 'b_hash', 'request_hash')
        self.assertEqual([tuple(r[k] for k in fields) for r in old_assignments], [tuple(r[k] for k in fields) for r in new_assignments])

    def test_strict_validator_still_rejects_reused_acquisition(self):
        candidates, _ = self.module.normalize_acquisition_provenance(self.source['candidates'])
        first = next(r for r in candidates if r['system'] == 'slidemate')
        other = next(r for r in candidates if r['system'] == 'slidemate' and r['generation_id'] != first['generation_id'])
        other['provenance']['acquisition_id'] = first['provenance']['acquisition_id']
        with self.assertRaisesRegex(ValueError, 'Acquisition reused as independent generation'):
            freeze(self.source['inventory'], candidates, self.source['mappings'], self.source['protocol'])
