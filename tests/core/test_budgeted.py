import json
import unittest
from collections import Counter

from slidemate.core.errors import InputError
from slidemate.core.pipelines.budgeted import author_budgeted
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.types import Deck, Slide
from slidemate.llm.base import ProviderError
from .support import ScriptedProvider, CRITIC_PASS, CRITIC_FAIL, request_data


def scenario(count, *, fail=None, invalid=None, critic=CRITIC_PASS):
    deck = Deck('lecture', 'source-revision', 'Whole lecture', 'en',
                tuple(Slide(i, f'Section {i}', f'Rule {i}: source evidence for section {i}.')
                      for i in range(1, count + 1)))
    catalog = {'concepts': [{'id': f'c{i}', 'title': f'Concept {i}', 'definition': f'Rule {i}.',
               'objective': f'Explain and apply rule {i}.', 'page': i,
               'evidence': [{'page': i, 'quote': f'Rule {i}: source evidence for section {i}.'}]}
               for i in range(1, count + 1)]}
    def questions(request):
        data = request_data(request)
        cid = data['concept']['id']
        if cid == fail:
            raise ProviderError('Deliberate transport failure', kind='timeout')
        if cid == invalid:
            return {'tasks': []}
        source = data['slides'][0]
        tasks = []
        for index, kind in enumerate(data['kinds']):
            task = {'kind': kind, 'question': f'How does {cid} apply in a new case?',
                    'reference_answer': f"Apply {source['text']}",
                    'bloom': data['bloom_targets'][index],
                    'rubric': [{'label': 'Reasoning', 'expected': source['text']}],
                    'anticipated_misconceptions': [{'id': 'm1', 'statement': 'The rule is reversed.'}],
                    'evidence': [{'page': source['page'], 'quote': source['text']}]}
            if kind == 'diagnose':
                task.update(stimulus='The rule is reversed, so the result must be the opposite.',
                            planted_misconception_id='m1')
            tasks.append(task)
        return {'tasks': tasks}
    return deck, ScriptedProvider({'curator': catalog, 'questioner': questions, 'critic': critic})


class BudgetedAuthoringTests(unittest.TestCase):
    def test_natural_catalog_sizes_each_get_twelve_slots_before_question_calls(self):
        for count in (3, 7, 12):
            with self.subTest(concepts=count):
                deck, provider = scenario(count)
                frozen = []
                def freeze(allocation):
                    self.assertEqual(provider.counts, {'curator': 1})
                    frozen.append(allocation)
                policy = AuthoringPolicy()
                result = author_budgeted(deck, provider, policy, on_allocation=freeze)
                self.assertEqual(len(result.allocation['slots']), 12)
                self.assertEqual(len(result.outcome.items), 12)
                self.assertEqual(len(result.outcome.bank.tasks), 12)
                self.assertEqual(len(result.outcome.catalog.concepts), count)
                self.assertEqual({s['concept_id'] for s in frozen[0]['slots']}, {f'c{i}' for i in range(1, count + 1)})
                self.assertEqual(provider.counts, {'curator': 1, 'questioner': count, 'critic': 12})
                self.assertEqual(result.outcome.policy_sha, policy.sha())
                expected = {slot['task_id']: slot['kind'] for slot in result.allocation['slots']}
                self.assertEqual({t.id: t.kind.value for t in result.outcome.bank.tasks}, expected)
                for unit in result.allocation['units']:
                    self.assertEqual(len(unit['kinds']), len(set(unit['kinds'])))
                self.assertEqual(frozen[0], result.allocation)

    def test_single_concept_stops_before_questioner_instead_of_forcing_diversity(self):
        deck, provider = scenario(1)
        with self.assertRaises(InputError):
            author_budgeted(deck, provider, AuthoringPolicy())
        self.assertEqual(provider.counts, {'curator': 1})

    def test_concept_transport_failure_preserves_all_planned_slots_without_refill(self):
        deck, provider = scenario(3, fail='c2')
        result = author_budgeted(deck, provider, AuthoringPolicy())
        self.assertEqual(len(result.outcome.items), 12)
        failed_slots = sum(s['concept_id'] == 'c2' for s in result.allocation['slots'])
        self.assertEqual(Counter(i.status for i in result.outcome.items), {'ok': 12-failed_slots, 'error': failed_slots})
        self.assertEqual(provider.counts['questioner'], 3)
        self.assertEqual(len(result.outcome.bank.tasks), 12-failed_slots)
        self.assertEqual({t.concept_id for t in result.outcome.bank.tasks}, {'c1', 'c3'})

    def test_invalid_draft_keeps_fixed_slots_and_existing_two_attempt_limit(self):
        deck, provider = scenario(3, invalid='c2')
        result = author_budgeted(deck, provider, AuthoringPolicy())
        self.assertEqual(len(result.outcome.items), 12)
        self.assertEqual(sum(i.status == 'invalid' for i in result.outcome.items), 4)
        self.assertEqual(provider.counts['questioner'], 4)
        self.assertEqual(provider.counts['critic'], 8)

    def test_failed_critic_keeps_questions_in_place_without_quality_reallocation(self):
        deck, provider = scenario(3, critic=CRITIC_FAIL)
        result = author_budgeted(deck, provider, AuthoringPolicy(critic_max_rounds=0))
        self.assertTrue(all(item.status == 'flagged' for item in result.outcome.items))
        self.assertEqual(len(result.outcome.bank.tasks), 12)
        self.assertEqual(provider.counts['questioner'], 3)
        self.assertEqual(provider.counts['critic'], 12)
        self.assertFalse(result.allocation['quality_selection'])

    def test_allocation_callback_cannot_change_execution_and_failure_aborts_before_questions(self):
        deck, provider = scenario(3)
        result = author_budgeted(deck, provider, AuthoringPolicy(),
                                 on_allocation=lambda value: value['units'].clear())
        self.assertEqual(len(result.outcome.bank.tasks), 12)
        deck, provider = scenario(3)
        def broken_write(value):
            raise OSError('Cannot freeze allocation')
        with self.assertRaises(OSError):
            author_budgeted(deck, provider, AuthoringPolicy(), on_allocation=broken_write)
        self.assertEqual(provider.counts, {'curator': 1})


if __name__ == '__main__':
    unittest.main()
