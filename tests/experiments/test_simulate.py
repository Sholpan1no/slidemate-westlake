import json
import unittest
from pathlib import Path

try:
    from core.support import CRITIC_PASS, CURATOR_OK, ScriptedProvider, assessment, questioner_script, request_data
except ImportError:  # unittest discovery from the repository root
    from tests.core.support import CRITIC_PASS, CURATOR_OK, ScriptedProvider, assessment, questioner_script, request_data
from slidemate.core.pipelines import author_deck
from slidemate.core.policy import FULL_AUTHORING, resolve_policies
from slidemate.experiments.evalset import load_lecture
from slidemate.experiments.simulate import (DEFAULT_PERSONA, ChatTutorCondition, RestudyCondition, SimulatedStudent, SlideMateTutoring,
                                            gains, load_persona, simulate_concept, tutoring_condition)

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures' / 'decks' / 'demo'


class FakeJudge:
    """Scores an answer 1.0 when it mentions 'zero' or 'λ^2', else 0.0; records calls."""

    def __init__(self):
        self.stages, self.calls = [], []

    def answer_score(self, question, reference, answer):
        self.calls.append(answer)
        score = 1.0 if ('zero' in answer or 'λ^2' in answer) else 0.0
        return {'correct': score == 1.0, 'score': score}


def student_script(request):
    data = request_data(request)
    mode = data['mode']
    if mode == 'test':
        learned = any(t.get('kind') in ('explanation', 'reference', 'hint', 'restudy') for t in data['session'])
        return {'answer': 'The perpendicular part goes to zero, so λ^2 = λ.' if learned else 'I think both eigenvalues are -1.'}
    attempts = sum(1 for t in data['session'] if t.get('role') == 'student')
    return {'answer': f'The perpendicular direction flips, so the eigenvalue is -1, I believe (attempt {attempts + 1}).'}


def script():
    return {'curator': CURATOR_OK, 'questioner': questioner_script, 'critic': CRITIC_PASS, 'student': student_script,
            'assessor': assessment('misconception', quote='flips', misconception='m1', statuses=('met', 'incorrect'), feedback='The line part is right.'),
            'tutor_hint': lambda r: {'hint': f"See page 1 (hint {request_data(r)['hint_index']}).", 'kind': 'evidence'},
            'tutor_explanation': {'explanation': 'Vectors on the line stay; the perpendicular part goes to zero.'},
            'tutor_prompt': 'Think about what happens to the perpendicular component.'}


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.lecture = load_lecture(FIXTURE)
        self.provider = ScriptedProvider(script())
        self.bank = author_deck(self.lecture.deck, self.provider, FULL_AUTHORING).bank
        self.tasks = tuple(t for t in self.bank.tasks if t.concept_id == 'c1')[:2]

    def test_student_carries_session_and_seeded_belief(self):
        persona = load_persona(DEFAULT_PERSONA)
        student = SimulatedStudent(self.provider, persona, misconception=self.lecture.instructor.misconceptions[0])
        student.answer('Why?')
        data = request_data([r for r in self.provider.calls if r.tag == 'student'][-1])
        self.assertIn('reverses the perpendicular', data['misconception'])
        self.assertEqual(data['session'], [])

    def test_full_protocol_measures_gain_after_a_slidemate_session(self):
        judge = FakeJudge()
        student = SimulatedStudent(self.provider, load_persona(DEFAULT_PERSONA), misconception=self.lecture.instructor.misconceptions[0])
        condition = SlideMateTutoring(self.provider, resolve_policies('full')[1])
        outcome = simulate_concept(lecture=self.lecture, concept_id='proj', tasks=self.tasks, condition=condition, student=student, judge=judge, max_attempts=3)
        self.assertEqual(outcome['status'], 'ok')
        self.assertEqual(outcome['pretest']['retention'], 0.0)
        self.assertEqual(outcome['posttest']['transfer'], 1.0)
        self.assertEqual(outcome['gains'], {'retention': 1.0, 'transfer': 1.0})
        self.assertEqual(outcome['detected'][0]['misconception_id'], 'm1')
        self.assertTrue(outcome['hints'])
        session = outcome['session']
        self.assertEqual(session['tasks'][0]['hints_used'], 3)
        self.assertTrue(session['tasks'][0]['exposed'])

    def test_pretest_filter_skips_known_concepts(self):
        provider = ScriptedProvider({**script(), 'student': {'answer': 'The perpendicular part goes to zero.'}})
        student = SimulatedStudent(provider, load_persona(DEFAULT_PERSONA))
        outcome = simulate_concept(lecture=self.lecture, concept_id='proj', tasks=self.tasks, condition=SlideMateTutoring(provider), student=student, judge=FakeJudge())
        self.assertEqual(outcome['status'], 'skipped_known')

    def test_restudy_and_chat_tutor_conditions(self):
        student = SimulatedStudent(self.provider, load_persona(DEFAULT_PERSONA))
        result = RestudyCondition(budget_chars=200).run(self.tasks, self.lecture, student)
        self.assertTrue(all(t.kind == 'restudy' for t in result.turns))
        self.assertLessEqual(sum(len(t.text) for t in result.turns), 200)
        chat = ChatTutorCondition(self.provider, max_turns=2)
        result = chat.run(self.tasks[:1], self.lecture, student)
        self.assertEqual(len(result.responses), 2)
        self.assertIn('Lecture:', [r for r in self.provider.calls if r.tag == 'tutor_prompt'][0].system)
        self.assertEqual(tutoring_condition('answer_first', self.provider).policy.try_first, False)
        with self.assertRaises(ValueError):
            tutoring_condition('mystery', self.provider)

    def test_gain_formula(self):
        self.assertEqual(gains({'retention': 0.5, 'transfer': None}, {'retention': 1.0, 'transfer': 0.5}), {'retention': 1.0, 'transfer': None})


if __name__ == '__main__':
    unittest.main()
