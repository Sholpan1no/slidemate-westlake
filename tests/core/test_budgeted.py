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
    drafts = []
    def distinct_case():
        # Letters only: a number-only change would (rightly) count as a repeat.
        n = len(drafts); drafts.append(n)
        letters = 'abcdefghijklmnopqrstuvwxyz'
        return ' '.join(letters[(n * 5 + k) % 26] + letters[(n * 11 + 3 * k) % 26] + letters[(n + 7 * k) % 26]
                        for k in range(10))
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
            task = {'kind': kind, 'question': f'How does {cid} apply in the new case {distinct_case()}?',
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
    def test_each_fixed_slot_sees_preceding_accepted_siblings_and_keeps_ids(self):
        deck, provider = scenario(2)
        original = provider.script['questioner']
        requests, progress = [], []
        def capture(request):
            data = request_data(request)
            requests.append(data)
            return original(request)
        provider.script['questioner'] = capture
        result = author_budgeted(deck, provider, AuthoringPolicy(), budget=6,
            on_progress=lambda items, stages: progress.append(len(items)))
        self.assertEqual(progress, [1, 2, 3, 4, 5, 6])
        self.assertTrue(all(len(data['kinds']) == 1 for data in requests))
        self.assertEqual([len(data['accepted_tasks']) for data in requests], list(range(6)))
        ids = [item.task.id for item in result.outcome.items]
        self.assertEqual(ids, ['c1-q1', 'c1-q2', 'c1-q3', 'c2-q1', 'c2-q2', 'c2-q3'])
        self.assertEqual(set(ids), {slot['task_id'] for slot in result.allocation['slots']})
        self.assertEqual([t['id'] for t in requests[2]['accepted_tasks']], ids[:2])
        self.assertEqual([d['bloom_targets'][0] for d in requests],
                         [AuthoringPolicy().bloom_target(i) for i in range(6)])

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
                self.assertEqual(provider.counts, {'curator': 1, 'questioner': 12, 'critic': 12})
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
        self.assertEqual(provider.counts['questioner'], 12)
        self.assertEqual(len(result.outcome.bank.tasks), 12-failed_slots)
        self.assertEqual({t.concept_id for t in result.outcome.bank.tasks}, {'c1', 'c3'})

    def test_invalid_draft_keeps_fixed_slots_and_existing_two_attempt_limit(self):
        deck, provider = scenario(3, invalid='c2')
        result = author_budgeted(deck, provider, AuthoringPolicy())
        self.assertEqual(len(result.outcome.items), 12)
        self.assertEqual(sum(i.status == 'invalid' for i in result.outcome.items), 4)
        self.assertEqual(provider.counts['questioner'], 16)
        self.assertEqual(provider.counts['critic'], 8)

    def test_failed_critic_keeps_questions_in_place_without_quality_reallocation(self):
        deck, provider = scenario(3, critic=CRITIC_FAIL)
        result = author_budgeted(deck, provider, AuthoringPolicy(critic_max_rounds=0))
        self.assertTrue(all(item.status == 'flagged' for item in result.outcome.items))
        self.assertEqual(len(result.outcome.bank.tasks), 0)
        self.assertEqual(sum(item.task is not None for item in result.outcome.items), 12)
        self.assertEqual(provider.counts['questioner'], 12)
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


def test_allocation_v2_refills_distinct_planned_kinds_before_repeating():
    from types import SimpleNamespace as C
    from slidemate.core.pipelines.budgeted import ALLOCATION_V1, ALLOCATION_V2, _refill_order
    a, b, c = C(id='a', task_kinds=('explain',)), C(id='b', task_kinds=('apply', 'explain')), C(id='c', task_kinds=('diagnose', 'contrast', 'explain'))
    priority = [a, b, c]
    # v1 is unchanged: plain round-robin over priority, ignoring planned kinds.
    assert [x.id for x in _refill_order(priority, priority, 8, ALLOCATION_V1)] == ['a', 'b', 'c', 'a', 'b']
    # v2 spends refills on the three unused planned kinds (b:1, c:2) first, then round-robins.
    assert [x.id for x in _refill_order(priority, priority, 8, ALLOCATION_V2)] == ['b', 'c', 'c', 'a', 'b']
    assert [x.id for x in _refill_order(priority, priority, 4, ALLOCATION_V2)] == ['b']


def test_until_target_stops_exactly_at_accepted_target_in_slot_order():
    deck, provider = scenario(3)
    result = author_budgeted(deck, provider, AuthoringPolicy(), budget=9, accepted_target=4)
    items = result.outcome.items
    assert [i.status for i in items] == ['ok'] * 4
    # Round-robin slot order: every concept gets its first slot before any refill.
    assert [i.concept_id for i in items] == ['c1', 'c2', 'c3', 'c1']
    assert len(result.outcome.bank.tasks) == 4
    assert result.allocation['stopping']['slots_drafted'] == 4
    assert result.allocation['stopping']['accepted_target'] == 4


def test_until_target_rejects_target_above_cap():
    import pytest
    deck, provider = scenario(3)
    with pytest.raises(InputError):
        author_budgeted(deck, provider, AuthoringPolicy(), budget=4, accepted_target=5)


def test_verbatim_dedup_override_is_opt_in():
    from slidemate.core.pipelines.independent_gates import _dedup_system, VERBATIM_DEDUP, SYSTEMS
    assert _dedup_system(SYSTEMS['duplicate'], 'semantic') == SYSTEMS['duplicate']
    assert _dedup_system(SYSTEMS['duplicate'], 'verbatim').endswith(VERBATIM_DEDUP)


def test_verbatim_mode_compares_only_with_shared_page_concepts():
    def run(dedup):
        deck, provider = scenario(3)          # each concept cites only its own page
        original = provider.script['questioner']
        seen = []
        def capture(request):
            seen.append(len(request_data(request)['accepted_tasks']))
            return original(request)
        provider.script['questioner'] = capture
        author_budgeted(deck, provider, AuthoringPolicy(), budget=6, accepted_target=6, dedup=dedup)
        return seen
    # Slot order c1,c2,c3,c1,c2,c3: a refill sees only its own concept's earlier task.
    assert run('verbatim') == [0, 0, 0, 1, 1, 1]
    assert run('semantic') == [0, 1, 2, 3, 4, 5]


def _coverage_deck(n=12):
    return Deck('lecture', 'rev', 'Whole lecture', 'en',
                tuple(Slide(i, f'Section {i}', f'Rule {i}: source evidence for section {i}.') for i in range(1, n + 1)))


def _curator_for(pages_seen):
    def curator(request):
        data = request_data(request)
        pages = [s['page'] for s in data['slides']]
        pages_seen.append(pages)
        chosen = pages[-4:] if len(pages_seen) == 1 else pages[:3]     # first pass misses the start
        chosen = chosen[:data['max_concepts']]                          # respects the stated limit
        return {'concepts': [{'id': f'c{k}', 'title': f'T{p}', 'definition': f'Rule {p}.', 'objective': f'Explain rule {p}.',
                              'page': p, 'evidence': [{'page': p, 'quote': f'Rule {p}: source evidence for section {p}.'}]}
                             for k, p in enumerate(chosen, 1)]}
    return curator


def test_coverage_pass_adds_concepts_for_a_large_uncovered_block():
    from slidemate.core.pipelines.budgeted import coverage_pass
    from slidemate.core.pipelines.authoring import build_catalog
    deck, seen = _coverage_deck(12), []
    provider = ScriptedProvider({'curator': _curator_for(seen)})
    first = build_catalog(deck, provider, AuthoringPolicy())
    assert [c.page for c in first.concepts] == [9, 10, 11, 12]
    merged, record = coverage_pass(deck, first, provider, AuthoringPolicy(max_concepts=6),
                                   prompts=None or __import__('slidemate.core.prompts', fromlist=['x']).DEFAULT_PROMPTS,
                                   params=__import__('slidemate.core.agents.base', fromlist=['x']).JSON_PARAMS, stages=[])
    assert record['triggered'] and record['uncovered_blocks'] == [[1, 8]]
    assert seen[1] == list(range(1, 9))                    # second pass sees only the uncovered block
    assert [c.id for c in merged.concepts] == ['c1', 'c2', 'c3', 'c4', 'c5', 'c6']   # limit 6 respected
    assert [c.page for c in merged.concepts][4:] == [1, 2]


def test_coverage_pass_ignores_small_gaps():
    from slidemate.core.pipelines.budgeted import coverage_pass
    from slidemate.core.prompts import DEFAULT_PROMPTS
    from slidemate.core.agents.base import JSON_PARAMS
    from slidemate.core.types import Catalog, Concept
    deck = _coverage_deck(12)
    catalog = Catalog('lecture', 'rev', tuple(Concept(f'c{p}', 'T', 'D', p) for p in (1, 3, 4, 5, 7, 8, 9, 11, 12)))
    provider = ScriptedProvider({})
    merged, record = coverage_pass(deck, catalog, provider, AuthoringPolicy(max_concepts=26),
                                   prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=[])
    assert not record['triggered'] and merged is catalog and not provider.calls


def test_failed_coverage_pass_keeps_first_catalog_and_is_recorded():
    from slidemate.core.pipelines.budgeted import coverage_pass
    from slidemate.core.pipelines.authoring import build_catalog
    from slidemate.core.prompts import DEFAULT_PROMPTS
    from slidemate.core.agents.base import JSON_PARAMS
    deck, seen = _coverage_deck(12), []
    good = _curator_for(seen)
    provider = ScriptedProvider({'curator': good})
    first = build_catalog(deck, provider, AuthoringPolicy())
    provider.script['curator'] = {'concepts': []}                     # second pass returns nothing usable
    merged, record = coverage_pass(deck, first, provider, AuthoringPolicy(max_concepts=6),
                                   prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, stages=[])
    assert record['triggered'] and 'error' in record and merged is first
