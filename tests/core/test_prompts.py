import json
import unittest
from pathlib import Path
from unittest.mock import patch

import slidemate.core.prompts as prompts
from slidemate.core.errors import PromptIntegrityError
from slidemate.core.prompts import DEFAULT_PROMPTS, PromptSet, load_prompt, prompt_manifest, verify_manifest


class PromptTests(unittest.TestCase):
    def test_manifest_matches_every_prompt_file_and_role(self):
        folder = Path(prompts.__file__).parent
        listed = json.loads((folder / 'manifest.json').read_text())['sha256']
        on_disk = {p.name for p in folder.glob('*.txt')}
        self.assertEqual(set(listed), on_disk)
        self.assertEqual(prompt_manifest(), listed)
        self.assertEqual(set(verify_manifest()), on_disk)
        for role, name in DEFAULT_PROMPTS.files.items():
            self.assertIn(name, on_disk, role)

    def test_drift_is_detected(self):
        with patch.object(prompts, 'load_prompt', lambda name: load_prompt(name) + ' '):
            with self.assertRaises(PromptIntegrityError):
                verify_manifest(['critic.v1.txt'])
        with self.assertRaises(PromptIntegrityError):
            verify_manifest(['missing.v9.txt'])

    def test_prompt_sets_override_roles(self):
        custom = DEFAULT_PROMPTS.with_overrides({'critic': 'critic.v1.txt'})
        self.assertEqual(custom.file('critic'), 'critic.v1.txt')
        self.assertTrue(custom.verify(['critic']).verified)
        with self.assertRaises(ValueError):
            DEFAULT_PROMPTS.with_overrides({'oracle': 'x.txt'})
        with self.assertRaises(ValueError):
            load_prompt('../secret.txt')

    def test_paper_roles_mention_their_contracts(self):
        self.assertIn('"concepts"', DEFAULT_PROMPTS.text('curator'))
        self.assertIn('anticipated misconceptions', DEFAULT_PROMPTS.text('questioner'))
        for check in ('bloom_ok', 'own_words_ok', 'diagnostic_ok', 'grounded_ok'):
            self.assertIn(check, DEFAULT_PROMPTS.text('critic'))
        self.assertIn('nonattempt', DEFAULT_PROMPTS.text('assessor'))


if __name__ == '__main__':
    unittest.main()
