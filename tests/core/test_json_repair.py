"""Optional validation feedback changes web retries without changing legacy requests."""
from dataclasses import replace
import json
import unittest

from slidemate.core.agents.base import call_json, call_json_staged
from slidemate.core.errors import ModelOutputError
from slidemate.core.pipelines.web_authoring import author_unit, build_catalog, concept_slides
from slidemate.core.policy import AuthoringPolicy
from slidemate.llm.base import GenerationParams, Message, Request
from slidemate.llm.mock import MockProvider
from .support import CRITIC_FAIL, CRITIC_PASS, CURATOR_OK, ScriptedProvider, deck, full_script, questioner_script, request_data


def request():
    return Request('Return a JSON object with value=1.',
                   (Message('user', json.dumps({'source': 'ORIGINAL_SOURCE', 'schema': {'value': 'integer'}})),),
                   params=GenerationParams(seed=7), tag='curator')


def validate(data):
    if data.get('value') != 1:
        raise ModelOutputError('value must equal 1')
    return data['value']


class JSONRepairTests(unittest.TestCase):
    def test_default_retry_preserves_existing_research_feedback(self):
        provider = MockProvider({'curator': ['{"value":0}', '{"value":1}']})
        original = request()
        value, responses = call_json(provider, original, parse=validate)
        self.assertEqual(value, 1)
        self.assertEqual(len(responses), 2)
        self.assertIs(provider.calls[0], original)
        self.assertEqual(provider.calls[1].params.seed, 8)
        self.assertEqual(provider.calls[1].messages[:1], original.messages)
        self.assertEqual(provider.calls[1].messages[1].text, '{"value":0}')
        self.assertIn('failed validation', provider.calls[1].messages[2].text)

    def test_enabled_retry_preserves_source_and_adds_only_parser_feedback(self):
        provider = MockProvider({'curator': ['{"value":0,"private":"RAW_FAILED_ANSWER"}', '{"value":1}']})
        original = request()
        value, _ = call_json(provider, original, parse=validate, repair_feedback=True)
        self.assertEqual(value, 1)
        self.assertEqual(len(provider.calls), 2)
        retry = provider.calls[1]
        self.assertEqual(retry.system, original.system)
        self.assertEqual(retry.messages[:-1], original.messages)
        self.assertEqual(retry.params, original.with_params(seed=8).params)
        self.assertEqual(retry.messages[-1].role, 'user')
        self.assertIn('value must equal 1', retry.messages[-1].text)
        self.assertIn('complete corrected JSON object', retry.messages[-1].text)
        self.assertNotIn('RAW_FAILED_ANSWER', json.dumps(retry.canonical()))

    def test_enabled_failure_is_still_bounded_and_stages_do_not_store_raw_output(self):
        provider = MockProvider({'curator': '{"value":0,"private":"RAW_FAILED_ANSWER"}'})
        complete = provider.complete
        provider.complete = lambda r: replace(complete(r), raw={'reasoning_content': 'PRIVATE_REASONING'})
        stages = []
        with self.assertRaisesRegex(ModelOutputError, r'value must equal 1 \(after 2 attempts\)'):
            call_json_staged(provider, request(), stages, parse=validate, repair_feedback=True)
        self.assertEqual(len(provider.calls), 2)
        self.assertEqual(stages[0]['calls'], 2)
        self.assertNotIn('RAW_FAILED_ANSWER', json.dumps(stages))
        self.assertNotIn('PRIVATE_REASONING', json.dumps(stages))
        self.assertNotIn('RAW_FAILED_ANSWER', json.dumps(provider.calls[1].canonical()))

    def test_zero_retry_budget_does_not_gain_an_attempt_when_feedback_is_enabled(self):
        provider = MockProvider({'curator': '{"value":0}'})
        with self.assertRaisesRegex(ModelOutputError, 'after 1 attempts'):
            call_json(provider, request(), parse=validate, retries=0, repair_feedback=True)
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(len(provider.calls[0].messages), 1)


class AuthoringRepairTests(unittest.TestCase):
    def setUp(self):
        self.deck = deck()
        self.policy = AuthoringPolicy(max_concepts=2, kinds=('explain', 'apply', 'diagnose'), critic_max_rounds=1)

    def test_curator_retry_receives_the_quote_error_and_original_full_lecture(self):
        invalid = json.loads(json.dumps(CURATOR_OK))
        invalid['concepts'][0]['evidence'][0]['quote'] = 'invented evidence'
        provider = ScriptedProvider({'curator': [invalid, CURATOR_OK]})
        catalog = build_catalog(self.deck, provider, self.policy, repair_feedback=True)
        self.assertEqual(len(catalog.concepts), 2)
        self.assertEqual(provider.counts['curator'], 2)
        self.assertEqual(provider.calls[1].messages[0], provider.calls[0].messages[0])
        self.assertIn('verbatim', provider.calls[1].messages[-1].text)
        self.assertEqual(len(request_data(provider.calls[1])['slides']), len(self.deck.slides))

    def test_questioner_and_critic_schema_retries_receive_feedback_independently(self):
        script = full_script()
        script['questioner'] = lambda r: {'tasks': []} if len(r.messages) == 1 else questioner_script(r)
        script['critic'] = ['invalid JSON', CRITIC_PASS]
        provider = ScriptedProvider(script)
        catalog = build_catalog(self.deck, provider, self.policy)
        concept = catalog.concepts[0]
        items = author_unit(concept, concept_slides(self.deck, concept), self.deck, provider,
                            self.policy, language='en', repair_feedback=True)
        self.assertEqual([i.status for i in items], ['ok', 'ok', 'ok'])
        self.assertEqual(provider.counts['questioner'], 2)
        self.assertEqual(provider.counts['critic'], 4)
        self.assertEqual([len(r.messages) for r in provider.calls if r.tag == 'critic'], [1, 2, 1, 1])

    def test_bounded_critic_revision_also_uses_optional_schema_repair(self):
        script = full_script()
        script['questioner'] = lambda r: ({'tasks': []} if request_data(r)['previous'] and len(r.messages) == 1
                                         else questioner_script(r))
        script['critic'] = [CRITIC_FAIL, CRITIC_PASS]
        provider = ScriptedProvider(script)
        catalog = build_catalog(self.deck, provider, self.policy)
        concept = catalog.concepts[0]
        items = author_unit(concept, concept_slides(self.deck, concept), self.deck, provider,
                            self.policy, language='en', repair_feedback=True)
        self.assertEqual([i.rounds for i in items], [1, 0, 0])
        self.assertEqual([i.status for i in items], ['ok', 'ok', 'ok'])
        self.assertEqual(provider.counts['questioner'], 3)
        self.assertEqual(provider.counts['critic'], 4)


if __name__ == '__main__':
    unittest.main()
