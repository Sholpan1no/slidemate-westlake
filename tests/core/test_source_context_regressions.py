"""Source and retention regressions identified in the November ten-slot pilots."""
import copy
import unittest
from dataclasses import replace

from slidemate.core.agents import curator
from slidemate.core.errors import InputError, ModelOutputError
from slidemate.core.pipelines.budgeted import author_budgeted
from slidemate.core.pipelines.authoring import author_unit, build_catalog
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.types import Catalog, Concept, Deck, Evidence, Slide
from slidemate.llm.base import ProviderError
from .support import CRITIC_FAIL, CRITIC_PASS, ScriptedProvider, request_data
from .test_budgeted import scenario


class SourceContextRegressions(unittest.TestCase):
    def test_revisions_retain_previous_failed_reviews(self):
        import json
        feedback = ['Do not ask for unsupported causation.', 'Do not replace explanation with heading lookup.']
        reviews = [{**CRITIC_FAIL, 'feedback': message} for message in feedback] + [CRITIC_PASS]
        deck, provider = scenario(2, critic=reviews)
        seen = []
        original = provider.script['questioner']
        def capture(request):
            data = request_data(request)
            if data.get('previous'):
                seen.append(json.loads(data['critique']))
            return original(request)
        provider.script['questioner'] = capture
        concept = Concept('c1', 'Rule', 'Rule 1.', 1)
        result = author_unit(concept, deck.slides[:1], replace(deck, slides=deck.slides[:1]),
                             provider, AuthoringPolicy(kinds=('explain',), critic_max_rounds=2), language='en')
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0]['earlier_failed_reviews'], [])
        self.assertEqual(seen[1]['earlier_failed_reviews'], [feedback[0]])
        self.assertEqual(seen[1]['current_review'], feedback[1])
        self.assertEqual(result[0].status, 'ok')

    def test_citation_repair_shows_original_source_without_accepting_typo(self):
        import json
        from slidemate.core.agents.base import call_json, json_request
        text = 'Key comparison:\nalmu(1) = 2,\ngemu(1) = 1.\n(Not equal!)'
        deck = Deck('citation-regression', 'rev', 'Multiplicity', 'en', (Slide(7, 'Multiplicity', text),))
        bad = {'evidence': [{'page': 7, 'quote': 'alm u(1) = 2, gemu(1) = 1. (Not equal!)'}]}
        good = {'evidence': [{'page': 7, 'quote': 'almu(1) = 2,\ngemu(1) = 1.\n(Not equal!)'}]}
        seen = []

        def respond(request):
            seen.append(request)
            if len(seen) == 1:
                return json.dumps(bad)
            feedback = request.messages[-1].text
            self.assertIn('Supplied source excerpt', feedback)
            self.assertIn(json.dumps(text), feedback)
            self.assertIn('same citation validation', feedback)
            return json.dumps(good)

        parse = lambda data: curator.parse_evidence(data['evidence'], deck, required=True)
        request = json_request('test', {'source': text}, tag='curator')
        result, responses = call_json(ScriptedProvider({'curator': respond}), request, parse=parse, retries=1)
        self.assertEqual(len(responses), 2)
        self.assertEqual(result[0].quote, good['evidence'][0]['quote'])
        # Repeated invalid spelling and altered mathematical values still fail.
        for quote in [bad['evidence'][0]['quote'], 'almu(1) = 3, gemu(1) = 1.']:
            provider = ScriptedProvider({'curator': {'evidence': [{'page': 7, 'quote': quote}]}})
            with self.assertRaisesRegex(ModelOutputError, 'after 2 attempts'):
                call_json(provider, request, parse=parse, retries=1)

    def test_curator_cannot_validate_evidence_from_unsupplied_text_tail(self):
        deck, _ = scenario(2)
        deck = replace(deck, slides=(replace(deck.slides[0], text='x' * 10000 + ' HIDDEN_TAIL'), deck.slides[1]))
        provider = ScriptedProvider({'curator': {'concepts': [
            {'id': 'c1', 'title': 'Hidden', 'definition': 'Hidden', 'page': 1,
             'evidence': [{'page': 1, 'quote': 'HIDDEN_TAIL'}]}]}})
        with self.assertRaises(ModelOutputError):
            build_catalog(deck, provider, AuthoringPolicy(retries=0))

    def test_q6_both_declarations_reach_questioner_and_every_critic(self):
        # v2 q6 compared 1791 with 1789 but supplied only page 21. Quotes alone
        # cannot express the complete input plan (they are capped at three).
        deck = Deck('declarations', 'rev', 'Declarations', 'en', (
            Slide(20, '1789', 'Men are born and remain free and equal in rights.'),
            Slide(21, '1791', 'Woman is born free and remains equal to man in rights.')))
        catalog = Catalog(deck.id, deck.revision, (
            Concept('c1', 'Compare declarations', 'Compare subjects of rights.', 21,
                    (Evidence(21, 'Woman is born free'),), 'Compare both rights formulations.',
                    (21, 20), 'Page 20 is the 1789 source; page 21 is the 1791 rewrite.'),
            Concept('c2', '1791', 'Rights', 21, (Evidence(21, 'Woman is born free'),),
                    'Explain the rights claim.', (21,), 'The rights claim is on page 21.')))
        observed = []
        def question(request):
            data = request_data(request); observed.append(('questioner', data))
            return {'tasks': [{'kind': data['kinds'][0], 'question': 'Compare the claims and justify a distinction.',
                'reference_answer': 'The 1791 wording explicitly names woman.', 'bloom': 'analyze',
                'rubric': [{'label': 'Compare', 'expected': 'Explain the change in subject.'}],
                'evidence': [{'page': 21, 'quote': 'Woman is born free'}]}]}
        def review(request):
            observed.append(('critic', request_data(request)))
            return CRITIC_PASS
        provider = ScriptedProvider({'questioner': question, 'critic': review})
        result = author_budgeted(deck, provider, AuthoringPolicy(kinds=('explain',), require_explicit_context=True),
                                 budget=2, catalog=catalog)
        requests = [d for _, d in observed if d['concept']['id'] == 'c1']
        self.assertEqual(len(requests), 2)
        self.assertTrue(all([s['page'] for s in d['slides']] == [20, 21] for d in requests))
        self.assertEqual(result.allocation['units'][0]['source_context_payload'], requests[0]['slides'])
        self.assertEqual(result.allocation['slots'][0]['source_context_pages'], [20, 21])

    def test_explicit_context_cannot_silently_drop_unknown_pages_or_missing_plan(self):
        deck, _ = scenario(2)
        base = {'id':'c1', 'title':'Compare', 'definition':'Compare.', 'page':1,
                'evidence':[{'page':1, 'quote':'Rule 1:'}], 'objective':'Compare sources.'}
        policy = AuthoringPolicy(require_explicit_context=True)
        for context in ({}, {'context_pages':[1, 99], 'context_rationale':'Compare'},
                        {'context_pages':[True], 'context_rationale':'Compare'},
                        {'context_pages':[1, 1], 'context_rationale':'Compare'}):
            with self.subTest(context=context), self.assertRaises(ModelOutputError):
                curator.parse({'concepts':[{**base, **context}]}, deck, policy)

    def test_critic_transport_failure_preserves_all_structurally_valid_drafts(self):
        deck, provider = scenario(3)
        def failure(request):
            raise ProviderError('Critic unavailable', kind='timeout')
        provider.script['critic'] = failure
        result = author_budgeted(deck, provider, AuthoringPolicy(), budget=10)
        self.assertEqual(len(result.outcome.items), 10)
        self.assertEqual(len(result.outcome.bank.tasks), 0)
        self.assertEqual(sum(item.task is not None for item in result.outcome.items), 10)
        for item in result.outcome.items:
            self.assertEqual(item.status, 'error')
            self.assertTrue(item.task.flagged)
            self.assertEqual([h['event'] for h in item.history], ['draft', 'critic_error'])

    def test_revisions_and_flags_remain_in_each_slot(self):
        deck, provider = scenario(3, critic=CRITIC_FAIL)
        result = author_budgeted(deck, provider, AuthoringPolicy(critic_max_rounds=1), budget=10)
        self.assertEqual(len(result.outcome.items), 10)
        for item in result.outcome.items:
            self.assertEqual(item.status, 'flagged')
            self.assertEqual([h['event'] for h in item.history], ['draft', 'verdict', 'revision', 'verdict'])

    def test_unsupported_marker_cannot_pass_even_if_critic_accepts(self):
        deck, provider = scenario(2)
        original = provider.script['questioner']
        def unsupported(request):
            import json
            payload = json.loads(original(request))
            for task in payload['tasks']:
                task['reference_answer'] = 'UNSUPPORTED_TASK: No defensible counterexample is supported.'
            return json.dumps(payload)
        provider.script['questioner'] = unsupported
        result = author_budgeted(deck, provider, AuthoringPolicy(critic_max_rounds=0), budget=2)
        self.assertTrue(all(i.status == 'flagged' for i in result.outcome.items))
        self.assertTrue(all(not i.verdicts[0].grounded_ok for i in result.outcome.items))

    def test_failed_revision_keeps_initial_task_and_failed_verdict(self):
        deck, provider = scenario(2, critic=CRITIC_FAIL)
        original = provider.script['questioner']
        def revision_failure(request):
            if request_data(request).get('previous'):
                raise ProviderError('Revision unavailable', kind='timeout')
            return original(request)
        provider.script['questioner'] = revision_failure
        result = author_budgeted(deck, provider, AuthoringPolicy(), budget=2)
        for item in result.outcome.items:
            self.assertEqual(item.status, 'flagged')
            self.assertIsNotNone(item.task)
            self.assertFalse(item.verdicts[0].passed)
            self.assertEqual([h['event'] for h in item.history], ['draft', 'verdict', 'revision_error'])

    def test_standalone_authoring_rejects_quote_from_unsupplied_deck_page(self):
        deck, provider = scenario(2)
        concept = Concept('c2', 'Two', 'Two', 2)
        def wrong_page(request):
            import json
            return json.dumps({'tasks': [{'kind':'explain', 'question':'Why?', 'reference_answer':'Rule one',
                'rubric':[{'label':'Reason', 'expected':'Rule one'}],
                'evidence':[{'page':1, 'quote':'Rule 1:'}]}]})
        provider.script['questioner'] = wrong_page
        items = author_unit(concept, (deck.slides[1],), deck, provider,
                            AuthoringPolicy(kinds=('explain',)), language='en')
        self.assertEqual(items[0].status, 'invalid')
        self.assertNotIn('critic', provider.counts)

    def test_progress_snapshots_keep_completed_and_failed_units_detached(self):
        deck, provider = scenario(3, fail='c2')
        snapshots = []
        def progress(items, stages):
            snapshots.append((items, stages))
            # Stages/history contain dictionaries despite immutable outer tuples.
            # Callback mutation must never change final authoring provenance.
            stages[0]['callback_mutation'] = True
            if items[0].history:
                items[0].history[0]['callback_mutation'] = True
        result = author_budgeted(deck, provider, AuthoringPolicy(), budget=10, on_progress=progress)
        self.assertEqual(len(snapshots), 10)
        self.assertEqual(len(snapshots[-1][0]), 10)
        self.assertTrue(any(i.status == 'error' for i in snapshots[-1][0]))
        self.assertNotIn('callback_mutation', result.outcome.stages[0])
        self.assertNotIn('callback_mutation', result.outcome.items[0].history[0])
        self.assertLess(len(snapshots[0][0]), len(snapshots[1][0]))

    def test_repeat_reuses_catalog_and_checks_exact_slots_and_context(self):
        deck, provider = scenario(3)
        policy = AuthoringPolicy()
        first = author_budgeted(deck, provider, policy, budget=10)
        deck, repeat_provider = scenario(3)
        repeat = author_budgeted(deck, repeat_provider, policy, budget=10,
                                 catalog=first.outcome.catalog, frozen_allocation=first.allocation)
        self.assertNotIn('curator', repeat_provider.counts)
        self.assertEqual(first.allocation, repeat.allocation)
        changed_catalog = replace(first.outcome.catalog, concepts=(
            replace(first.outcome.catalog.concepts[0], objective='A different learning objective.'),
            *first.outcome.catalog.concepts[1:]))
        with self.assertRaises(InputError):
            author_budgeted(deck, repeat_provider, policy, budget=10,
                            catalog=changed_catalog, frozen_allocation=first.allocation)
        self.assertEqual(repeat_provider.counts['questioner'], 10)
        modified = copy.deepcopy(first.allocation)
        modified['slots'][0]['kind'] = 'contrast'
        with self.assertRaises(InputError):
            author_budgeted(deck, repeat_provider, policy, budget=10,
                            catalog=first.outcome.catalog, frozen_allocation=modified)

    def test_context_records_truncation_and_never_validates_unsupplied_tail(self):
        deck, provider = scenario(2)
        deck = replace(deck, slides=(replace(deck.slides[0], text='x'*10000+' hidden assertion'), deck.slides[1]))
        catalog = Catalog(deck.id, deck.revision, (
            Concept('c1','One','One',1), Concept('c2','Two','Two',2)))
        def hidden_quote(request):
            data = request_data(request)
            return {'tasks': [{'kind': data['kinds'][0], 'question':'Why?', 'reference_answer':'Hidden',
                'rubric':[{'label':'Hidden', 'expected':'Hidden'}],
                'evidence':[{'page':1, 'quote':'hidden assertion'}]}]}
        provider.script['questioner'] = lambda request: __import__('json').dumps(hidden_quote(request))
        result = author_budgeted(deck, provider, AuthoringPolicy(), budget=2, catalog=catalog)
        unit = result.allocation['units'][0]
        self.assertEqual(unit['truncated_pages'], [1])
        self.assertEqual(unit['source_context_payload'][0]['text'], 'x'*10000)
        self.assertNotIn('hidden assertion', str(unit['source_context_payload']))
        self.assertEqual(result.outcome.items[0].status, 'invalid')


if __name__ == '__main__':
    unittest.main()
