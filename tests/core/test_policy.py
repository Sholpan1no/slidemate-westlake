import unittest

from slidemate.core.errors import InputError, PolicyError
from slidemate.core.labels import Label
from slidemate.core.policy import (ABLATIONS, ANSWER_FIRST, AuthoringPolicy, PracticePolicy, can_explain, can_hint,
                                   check_answer, resolve_policies)
from slidemate.core.types import Assessment, Attempt, PracticeState


def state_after(labels, hints_used=0, exposed=False, gave_up=False):
    attempts = tuple(Attempt(i + 1, f'answer number {i}', Assessment(Label(l))) for i, l in enumerate(labels))
    return PracticeState('q', attempts, hints_used, exposed, gave_up, hint_after_attempt=hints_used)


class PolicyTests(unittest.TestCase):
    def test_seven_paper_ablations_are_named_conditions(self):
        for name in ('no_critic', 'no_bloom', 'no_open', 'no_catalog', 'no_evidence', 'no_try_first', 'no_feedback'):
            self.assertIn(name, ABLATIONS)
        a, p = resolve_policies('no_open')
        self.assertEqual(a.effective_kinds(), ('mcq',) * 5)
        self.assertEqual(resolve_policies({'authoring': {'kinds': ['explain', 'contrast']}})[0].effective_kinds(), ('explain', 'contrast'))
        a, p = resolve_policies('answer_first')
        self.assertEqual(p, ANSWER_FIRST)
        with self.assertRaises(ValueError):
            resolve_policies('no_such')
        with self.assertRaises(ValueError):
            resolve_policies({'authoring': {'bogus': 1}})

    def test_bloom_targets_cycle_and_switch_off(self):
        a = AuthoringPolicy()
        self.assertEqual([a.bloom_target(i) for i in range(4)], ['apply', 'analyze', 'evaluate', 'apply'])
        self.assertIsNone(AuthoringPolicy(bloom_targeting=False).bloom_target(0))
        with self.assertRaises(ValueError):
            AuthoringPolicy(bloom_mix=('fly',))

    def test_answer_checks(self):
        p = PracticePolicy()
        with self.assertRaises(InputError):
            check_answer('short', PracticeState('q'), p)
        s = state_after(['partial'])
        with self.assertRaises(PolicyError):
            check_answer('ANSWER   number 0', s, p)
        with self.assertRaises(PolicyError):
            check_answer('a fresh long answer', state_after(['partial'] * 8), p)
        self.assertEqual(check_answer('  a fresh long answer ', s, p), 'a fresh long answer')

    def test_try_first_unlock_rules(self):
        p = PracticePolicy(hints_total=3, strict_support_stages=True)
        self.assertFalse(can_explain(PracticeState('q'), p))
        self.assertTrue(can_explain(state_after(['understood']), p))
        self.assertFalse(can_explain(state_after(['partial', 'partial'], hints_used=2), p))
        self.assertFalse(can_explain(state_after(['partial'] * 3, hints_used=3), p))
        self.assertTrue(can_explain(state_after(['partial'] * 4, hints_used=3), p))
        self.assertTrue(can_explain(state_after(['partial'], gave_up=True), p))
        self.assertTrue(can_explain(PracticeState('q'), PracticePolicy(try_first=False)))

    def test_on_demand_hint_gate(self):
        p = PracticePolicy(hints_total=2)
        self.assertFalse(can_hint(PracticeState('q'), p))
        self.assertTrue(can_hint(state_after(['partial']), p))
        self.assertFalse(can_hint(state_after(['partial'], hints_used=1), p))
        self.assertFalse(can_hint(state_after(['partial', 'partial'], hints_used=2), p))
        self.assertFalse(can_hint(state_after(['understood']), p))
        self.assertFalse(can_hint(state_after(['partial']), PracticePolicy(feedback=False)))

    def test_policy_hashes_change_with_flags(self):
        self.assertNotEqual(AuthoringPolicy().sha(), AuthoringPolicy(critic_enabled=False).sha())


if __name__ == '__main__':
    unittest.main()
