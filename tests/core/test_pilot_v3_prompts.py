"""Lock the pilot's explicit review contracts, not claims of model compliance."""
import unittest

from slidemate.core.prompts import DEFAULT_PROMPTS


class PilotV3PromptContracts(unittest.TestCase):
    def setUp(self):
        self.prompts = DEFAULT_PROMPTS.with_overrides({
            'curator': 'curator.v3.txt', 'questioner': 'questioner.v4.txt',
            'critic': 'critic.v4.txt'}).verify(('curator', 'questioner', 'critic'))

    def test_comparison_context_is_explicit_not_limited_to_quotes(self):
        curator = self.prompts.text('curator')
        self.assertIn('"context_pages":[1]', curator)
        self.assertIn('"context_rationale"', curator)
        self.assertIn('BOTH sources', curator)
        self.assertIn('separate from the 1-3 evidence', curator)
        self.assertIn('actual slides payload', self.prompts.text('critic'))
        self.assertIn('1791 Declaration alone', self.prompts.text('critic'))

    def test_regression_gates_survive_prompt_changes(self):
        questioner, critic = (self.prompts.text(r) for r in ('questioner', 'critic'))
        for prompt in (questioner, critic):
            for phrase in ('subtracting years',
                           'incomplete response', 'UNSUPPORTED_TASK:',
                           'no counterexample can be constructed'):
                self.assertIn(phrase, prompt)
        self.assertIn('matching identical labels', questioner)
        self.assertIn('identical-label match', critic)
        self.assertIn('AND question/rubric assess the stated learning objective', critic)
        self.assertIn('set grounded_ok=false and diagnostic_ok=false', critic)
        self.assertIn('never substitute another kind', questioner)

    def test_catalog_is_not_independent_coverage(self):
        curator = self.prompts.text('curator')
        self.assertIn('American Revolution', curator)
        self.assertIn('not an independent inventory', curator)
        self.assertIn('Equal concept counts per section do not establish coverage', curator)


if __name__ == '__main__':
    unittest.main()
