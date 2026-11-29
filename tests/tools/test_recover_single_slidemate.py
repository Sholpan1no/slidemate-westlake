import importlib.util
import json
from pathlib import Path
import tempfile
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
spec = importlib.util.spec_from_file_location('recover_single_slidemate', ROOT / 'tools/recover_single_slidemate.py')
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class RecoveryTests(unittest.TestCase):
    def test_original_acceptances_are_sound_and_only_invalid_slots_remain(self):
        prior = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_04/beijing_normal_uni'
        if not prior.exists():
            self.skipTest('Private pilot evidence is local only')
        config, policy, params, prompts, deck, catalog, allocation, slots, contexts, items = recovery.inspect_prior(prior)
        errors = recovery.verify(items, slots, deck)
        self.assertEqual(errors, [f'{n}: status invalid' for n in list(range(21, 31)) + list(range(51, 62))])
        self.assertEqual(sum(item['status'] == 'ok' for item in items), 83)
        corrupted = json.loads(json.dumps(items))
        corrupted[1]['task']['question'] = corrupted[0]['task']['question']
        self.assertIn('2: exact duplicate question', recovery.verify(corrupted, slots, deck))
        corrupted = json.loads(json.dumps(items))
        corrupted[1]['task']['kind'] = 'diagnose'
        self.assertIn('2: task id/kind/concept mismatch', recovery.verify(corrupted, slots, deck))
        corrupted = json.loads(json.dumps(items))
        corrupted[1]['task']['evidence'][0]['quote'] = 'not in this PDF'
        self.assertTrue(any(x.startswith('2: invalid or out-of-scope citation') for x in recovery.verify(corrupted, slots, deck)))
