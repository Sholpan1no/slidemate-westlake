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
        self.assertEqual(len(outcome.bank.tasks), 10)
        self.assertEqual(provider.counts, {'curator': 1, 'questioner': 2, 'critic': 10})
        self.assertTrue(all(i.status == 'ok' and i.rounds == 0 for i in outcome.items))
        self.assertEqual({t.kind.value for t in outcome.bank.tasks}, {'explain', 'apply', 'counterexample', 'contrast', 'diagnose'})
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
        self.assertEqual(len(outcome.bank.tasks), 10)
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

    def test_bad_task_repairs_only_its_slot_and_keeps_valid_siblings(self):
        import copy
        from slidemate.core.pipelines.authoring import author_unit
        from .support import CURATOR_OK, questioner_script
        from slidemate.core.agents import curator
        policy = AuthoringPolicy(kinds=('explain', 'apply', 'contrast'), retries=0)
        concept = curator.parse(CURATOR_OK, deck(), policy).concepts[0]
        calls = []
        def questioner_response(request):
            calls.append(request)
            result = questioner_script(request)
            if len(calls) == 1:
                result = copy.deepcopy(result)
                result['tasks'][1]['kind'] = 'explain'  # only the second slot is invalid
            return result
        provider = ScriptedProvider({'questioner': questioner_response, 'critic': CRITIC_PASS})
        items = author_unit(concept, deck().slides, deck(), provider, policy, language='en', id_prefix='c1-q')
        self.assertEqual([i.status for i in items], ['ok', 'ok', 'ok'])
        self.assertEqual([i.task.id for i in items], ['c1-q1', 'c1-q2', 'c1-q3'])
        self.assertEqual([i.task.kind.value for i in items], ['explain', 'apply', 'contrast'])
        self.assertEqual(len(calls), 2)
        self.assertEqual(request_data(calls[1])['kinds'], ['apply'])
        self.assertEqual(items[0].task.question, 'explain question 1?')
        self.assertEqual(items[2].task.question, 'contrast question 3?')

    def test_slide_windows_cover_every_slide_once(self):
        d = deck()
        windows = slide_windows(d, 5)
        self.assertEqual([s.page for w in windows for s in w], [1, 2])
        self.assertEqual(len(slide_windows(d, 1)), 1)


if __name__ == '__main__':
    unittest.main()


class MultimodalInputTests(unittest.TestCase):
    """Teaching artefacts beyond text: slide images reach the agents when the policy asks for them."""

    def test_use_images_attaches_slide_images_to_all_authoring_agents(self):
        import io
        from PIL import Image
        from slidemate.core.types import Deck, ImageRef, Slide
        buffer = io.BytesIO()
        Image.new('RGB', (8, 6), (10, 20, 30)).save(buffer, format='PNG')
        image = ImageRef.from_bytes(buffer.getvalue(), 'image/png', 8, 6)
        base = deck()
        pictured = Deck(base.id, base.revision, base.title, base.language,
                        tuple(Slide(s.page, s.title, s.text, s.notes, image=image) for s in base.slides), base.source)
        provider = ScriptedProvider(full_script())
        author_deck(pictured, provider, AuthoringPolicy(use_images=True), prompts=DEFAULT_PROMPTS)
        by_tag = {}
        for request in provider.calls:
            by_tag.setdefault(request.tag, set()).add(request.has_images())
        self.assertEqual(by_tag['curator'], {True})
        self.assertEqual(by_tag['questioner'], {True})
        self.assertEqual(by_tag['critic'], {True})
        text_only = ScriptedProvider(full_script())
        author_deck(pictured, text_only, AuthoringPolicy(), prompts=DEFAULT_PROMPTS)
        self.assertFalse(any(r.has_images() for r in text_only.calls))
