import unittest

from slidemate.core.errors import PolicyError
from slidemate.core.labels import Label
from slidemate.core.pipelines import PracticeContext, PracticeRunner
from slidemate.core.policy import PracticePolicy, resolve_policies
from slidemate.core.types import Misconception
from .support import ScriptedProvider, assessment, deck, full_script, request_data, task

WRONG = assessment('misconception', quote='flips', misconception='m1', statuses=('met', 'incorrect'), feedback='The line part is right; the perpendicular part is wrong.')
PARTIAL = assessment('partial', quote='stay the same', statuses=('met', 'missing'), feedback='Say what happens to the perpendicular direction.')
RIGHT = assessment('understood', quote='sent to zero', statuses=('met', 'met'), feedback='Both criteria met.')


def runner(policy, assessor):
    script = full_script()
    script['assessor'] = assessor
    provider = ScriptedProvider(script)
    return PracticeRunner(provider, policy), provider


def ctx():
    return PracticeContext(task(), deck().slides, 'en', (Misconception('m1', 'Projection reverses the perpendicular direction.'),
                                                         Misconception('m2', 'Projection scales every vector by 1/2.')))


class TryFirstTests(unittest.TestCase):
    def test_full_policy_withholds_then_stages_three_hints(self):
        r, provider = runner(PracticePolicy(hints_total=3, strict_support_stages=True), [WRONG, PARTIAL, PARTIAL, RIGHT])
        c = ctx()
        state = r.start(c)
        self.assertEqual(state.turns, ())
        state = r.attempt(c, state, 'The perpendicular direction flips so eigenvalue -1.')
        self.assertIs(state.label, Label.MISCONCEPTION)
        self.assertEqual([t.kind for t in state.attempts[0].response], ['feedback', 'hint'])
        self.assertEqual(state.hints_used, 1)
        self.assertFalse(r.can_explain(state))
        with self.assertRaises(PolicyError):
            r.explain(c, state)
        state = r.attempt(c, state, 'Vectors on the line stay the same, not sure about the rest.')
        state = r.attempt(c, state, 'Vectors on the line stay the same and something else happens.')
        self.assertEqual(state.hints_used, 3)
        self.assertFalse(r.can_explain(state))
        hints = [t.text for t in state.turns if t.kind == 'hint']
        self.assertEqual(len(hints), 3)
        self.assertIn('(hint 3)', hints[-1])
        self.assertEqual(provider.counts['tutor_hint'], 3)
        state = r.attempt(c, state, 'Vectors on the line are unchanged and the perpendicular direction is sent to zero.')
        state = r.explain(c, state)
        self.assertTrue(state.exposed)
        self.assertEqual(state.turns[-1].kind, 'explanation')
        hint_requests = [request_data(q) for q in provider.calls if q.tag == 'tutor_hint']
        self.assertEqual(hint_requests[0]['assessment']['misconception_id'], 'm1')
        self.assertEqual(len(hint_requests[2]['previous_hints']), 2)

    def test_correct_answer_unlocks_the_explanation_at_once(self):
        r, provider = runner(PracticePolicy(), RIGHT)
        c = ctx()
        state = r.attempt(c, r.start(c), 'Vectors on the line are unchanged; the perpendicular direction is sent to zero.')
        self.assertEqual([t.kind for t in state.attempts[0].response], ['feedback', 'explanation'])
        self.assertTrue(state.exposed)
        self.assertNotIn('tutor_hint', provider.counts)

    def test_nonattempt_gets_no_hint_and_duplicates_are_refused(self):
        r, provider = runner(PracticePolicy(), [assessment('nonattempt', statuses=('missing', 'missing')), WRONG])
        c = ctx()
        state = r.attempt(c, r.start(c), 'Just tell me the answer please.')
        self.assertEqual([t.kind for t in state.attempts[0].response], ['nonattempt'])
        self.assertEqual(state.hints_used, 0)
        with self.assertRaises(PolicyError):
            r.attempt(c, state, 'JUST tell me   the answer please.')

    def test_give_up_unlocks_after_one_attempt(self):
        r, provider = runner(PracticePolicy(), WRONG)
        c = ctx()
        with self.assertRaises(PolicyError):
            r.give_up(c, r.start(c))
        state = r.attempt(c, r.start(c), 'The perpendicular direction flips so eigenvalue -1.')
        state = r.give_up(c, state)
        self.assertTrue(state.gave_up and state.exposed)


class AblationTests(unittest.TestCase):
    def test_no_try_first_shows_the_explanation_first_but_keeps_feedback(self):
        r, provider = runner(resolve_policies('no_try_first')[1], WRONG)
        c = ctx()
        state = r.start(c)
        self.assertEqual(state.turns[0].kind, 'explanation')
        state = r.attempt(c, state, 'The perpendicular direction flips so eigenvalue -1.')
        self.assertEqual([t.kind for t in state.attempts[0].response], ['feedback', 'hint'])

    def test_no_feedback_answers_with_the_reference_answer(self):
        r, provider = runner(resolve_policies('no_feedback')[1], WRONG)
        c = ctx()
        state = r.attempt(c, r.start(c), 'The perpendicular direction flips so eigenvalue -1.')
        self.assertEqual([t.kind for t in state.attempts[0].response], ['reference'])
        self.assertEqual(state.attempts[0].response[0].text, c.task.reference_answer)
        self.assertTrue(state.exposed)
        self.assertNotIn('tutor_hint', provider.counts)

    def test_answer_first_control(self):
        r, provider = runner(resolve_policies('answer_first')[1], WRONG)
        c = ctx()
        state = r.start(c)
        self.assertTrue(state.exposed)
        state = r.attempt(c, state, 'The perpendicular direction flips so eigenvalue -1.')
        self.assertEqual([t.kind for t in state.attempts[0].response], ['reference'])

    def test_uninformative_control_says_only_incorrect(self):
        r, provider = runner(resolve_policies('uninformative')[1], WRONG)
        c = ctx()
        state = r.attempt(c, r.start(c), 'The perpendicular direction flips so eigenvalue -1.')
        kinds = [(t.kind, t.text) for t in state.attempts[0].response]
        self.assertEqual(kinds, [('feedback', 'Incorrect, try again.'), ('control', 'Incorrect, try again.')])
        self.assertNotIn('tutor_hint', provider.counts)
        self.assertEqual(state.hints_used, 1)

    def test_mismatched_control_targets_another_misconception(self):
        r, provider = runner(resolve_policies('mismatched')[1], WRONG)
        c = ctx()
        state = r.attempt(c, r.start(c), 'The perpendicular direction flips so eigenvalue -1.')
        feedback = state.attempts[0].response[0].text
        self.assertIn('scales every vector by 1/2', feedback)
        hint_request = request_data([q for q in provider.calls if q.tag == 'tutor_hint'][0])
        self.assertEqual(hint_request['assessment']['misconception_id'], 'm2')
        self.assertIs(state.attempts[0].assessment.label, Label.MISCONCEPTION)
        self.assertEqual(state.attempts[0].assessment.misconception_id, 'm1')


if __name__ == '__main__':
    unittest.main()
