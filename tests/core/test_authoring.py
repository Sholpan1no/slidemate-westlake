import unittest

from slidemate.core.pipelines import author_deck, slide_windows
from slidemate.core.policy import AuthoringPolicy, resolve_policies
from slidemate.core.prompts import DEFAULT_PROMPTS
from .support import CRITIC_FAIL, CRITIC_PASS, ScriptedProvider, deck, full_script, request_data


class AuthoringPipelineTests(unittest.TestCase):
    def test_full_pipeline_builds_catalog_and_three_tasks_per_concept(self):
        provider = ScriptedProvider(full_script())
        outcome = author_deck(deck(), provider, AuthoringPolicy(), prompts=DEFAULT_PROMPTS)
        self.assertEqual(len(outcome.catalog.concepts), 2)
        self.assertEqual(len(outcome.bank.tasks), 6)
        self.assertEqual(provider.counts, {'curator': 1, 'questioner': 2, 'critic': 6})
        self.assertTrue(all(i.status == 'ok' and i.rounds == 0 for i in outcome.items))
        self.assertEqual({t.kind.value for t in outcome.bank.tasks}, {'explain', 'apply', 'counterexample'})
        self.assertEqual(outcome.bank.policy_sha, AuthoringPolicy().sha())

    def test_critic_feedback_drives_a_bounded_revision_loop(self):
        script = full_script()
        script['critic'] = [CRITIC_FAIL, CRITIC_PASS]
        provider = ScriptedProvider(script)
        outcome = author_deck(deck(), provider, AuthoringPolicy(critic_max_rounds=3), prompts=DEFAULT_PROMPTS)
        first = outcome.items[0]
        self.assertEqual(first.rounds, 1)
        self.assertEqual(first.status, 'ok')
        self.assertIn('revised', first.task.question)
        self.assertEqual(first.task.id, 'c1-q1')
        revision = [r for r in provider.calls if r.tag == 'questioner' and request_data(r)['critique']]
        self.assertEqual(len(revision), 1)
        self.assertEqual(request_data(revision[0])['kinds'], ['explain'])

    def test_drafts_that_keep_failing_are_flagged_for_the_instructor(self):
        script = full_script()
        script['critic'] = CRITIC_FAIL
        provider = ScriptedProvider(script)
        outcome = author_deck(deck(), provider, AuthoringPolicy(critic_max_rounds=2), prompts=DEFAULT_PROMPTS)
        self.assertTrue(all(i.status == 'flagged' and i.task.flagged and i.rounds == 2 for i in outcome.items))
        self.assertEqual(len(outcome.items[0].verdicts), 3)
        self.assertIn('recall', outcome.items[0].task.critique)

    def test_ablations_change_the_calls_not_the_budget(self):
        d = deck()
        no_critic = ScriptedProvider(full_script())
        author_deck(d, no_critic, resolve_policies('no_critic')[0], prompts=DEFAULT_PROMPTS)
        self.assertNotIn('critic', no_critic.counts)
        no_catalog = ScriptedProvider(full_script())
        outcome = author_deck(d, no_catalog, resolve_policies({'authoring': {'use_catalog': False, 'max_concepts': 2}})[0], prompts=DEFAULT_PROMPTS)
        self.assertNotIn('curator', no_catalog.counts)
        self.assertIsNone(outcome.catalog)
        self.assertEqual(len(outcome.bank.tasks), 6)
        self.assertTrue(all(t.concept_id is None for t in outcome.bank.tasks))
        no_open = ScriptedProvider(full_script())
        outcome = author_deck(d, no_open, resolve_policies('no_open')[0], prompts=DEFAULT_PROMPTS)
        self.assertTrue(all(t.kind.value == 'mcq' and len(t.options) == 4 for t in outcome.bank.tasks))
        no_bloom = ScriptedProvider(full_script())
        author_deck(d, no_bloom, resolve_policies('no_bloom')[0], prompts=DEFAULT_PROMPTS)
        self.assertIsNone(request_data([r for r in no_bloom.calls if r.tag == 'questioner'][0])['bloom_target'])
        no_evidence = ScriptedProvider(full_script())
        outcome = author_deck(d, no_evidence, resolve_policies('no_evidence')[0], prompts=DEFAULT_PROMPTS)
        self.assertTrue(all(t.evidence == () for t in outcome.bank.tasks))
        self.assertTrue(all(c.evidence == () for c in outcome.catalog.concepts))

    def test_invalid_model_output_is_recorded_not_raised(self):
        script = full_script()
        script['questioner'] = {'tasks': []}
        outcome = author_deck(deck(), ScriptedProvider(script), AuthoringPolicy(retries=0), prompts=DEFAULT_PROMPTS)
        self.assertEqual([i.status for i in outcome.items], ['invalid', 'invalid'])
        self.assertEqual(outcome.bank.tasks, ())

    def test_slide_windows_cover_every_slide_once(self):
        d = deck()
        windows = slide_windows(d, 5)
        self.assertEqual([s.page for w in windows for s in w], [1, 2])
        self.assertEqual(len(slide_windows(d, 1)), 1)


if __name__ == '__main__':
    unittest.main()
