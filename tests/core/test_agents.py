import json
import unittest

from slidemate.core.agents import assessor, critic, curator, questioner, tutor
from slidemate.core.errors import ModelOutputError
from slidemate.core.labels import Label
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import Hint
from .support import CURATOR_OK, assessment, deck, questioner_script, request_data, task


class CuratorTests(unittest.TestCase):
    def test_quotes_must_be_verbatim_on_the_cited_page(self):
        d, policy = deck(), AuthoringPolicy()
        catalog = curator.parse(CURATOR_OK, d, policy)
        self.assertEqual([c.id for c in catalog.concepts], ['c1', 'c2'])
        bad = json.loads(json.dumps(CURATOR_OK))
        bad['concepts'][0]['evidence'][0]['quote'] = 'sends the perpendicular to zero'
        with self.assertRaises(ModelOutputError):
            curator.parse(bad, d, policy)
        bad['concepts'][0]['evidence'][0] = {'page': 2, 'quote': 'sends its perpendicular direction to zero'}
        with self.assertRaises(ModelOutputError):
            curator.parse(bad, d, policy)

    def test_no_evidence_ablation_drops_quotes_and_the_request_says_so(self):
        d, policy = deck(), AuthoringPolicy(evidence_spans=False)
        request = curator.build_request(d, policy, prompts=DEFAULT_PROMPTS)
        self.assertFalse(request_data(request)['evidence'])
        self.assertEqual(request.tag, 'curator')
        no_quotes = {'concepts': [{'id': 'c1', 'title': 'P', 'definition': 'd', 'page': 1, 'evidence': []}]}
        self.assertEqual(curator.parse(no_quotes, d, policy).concepts[0].evidence, ())
        with self.assertRaises(ModelOutputError):
            curator.parse(no_quotes, d, AuthoringPolicy())


class QuestionerTests(unittest.TestCase):
    def test_kinds_count_and_order_are_enforced(self):
        d, policy = deck(), AuthoringPolicy()
        concept = curator.parse(CURATOR_OK, d, policy).concepts[0]
        request = questioner.build_request(concept, d.slides[:1], policy, language='en', prompts=DEFAULT_PROMPTS)
        tasks = questioner.parse(questioner_script(request), concept, d, policy)
        self.assertEqual([t.kind.value for t in tasks], ['explain', 'apply', 'counterexample', 'contrast', 'diagnose'])
        self.assertEqual([t.bloom for t in tasks], ['apply', 'analyze', 'evaluate', 'apply', 'analyze'])
        diagnose = tasks[-1]
        self.assertIn('flips', diagnose.stimulus)
        self.assertEqual(diagnose.planted_misconception_id, 'm1')
        self.assertIn('stimulus', diagnose.public_view())
        self.assertEqual(tasks[0].anticipated_misconceptions[0].concept_id, 'c1')
        data = questioner_script(request)
        data['tasks'].pop()
        with self.assertRaises(ModelOutputError):
            questioner.parse(data, concept, d, policy)
        data = questioner_script(request)
        data['tasks'][0]['kind'] = 'apply'
        with self.assertRaises(ModelOutputError):
            questioner.parse(data, concept, d, policy)

    def test_mcq_needs_four_options_with_one_correct(self):
        d, policy = deck(), AuthoringPolicy(open_questions=False)
        request = questioner.build_request(None, d.slides, policy, language='en', prompts=DEFAULT_PROMPTS)
        self.assertEqual(request_data(request)['kinds'], ['mcq'] * 5)
        tasks = questioner.parse(questioner_script(request), None, d, policy)
        self.assertEqual(len(tasks[0].options), 4)
        self.assertNotIn('correct', json.dumps(tasks[0].public_view()))
        data = questioner_script(request)
        data['tasks'][0]['options'][1]['correct'] = True
        with self.assertRaises(ModelOutputError):
            questioner.parse(data, None, d, policy)

    def test_diagnose_tasks_need_a_stimulus_and_a_planted_misconception(self):
        d, policy = deck(), AuthoringPolicy(kinds=('diagnose',))
        request = questioner.build_request(None, d.slides, policy, language='en', prompts=DEFAULT_PROMPTS)
        data = questioner_script(request)
        data['tasks'][0]['planted_misconception_id'] = 'm9'
        with self.assertRaises(ModelOutputError):
            questioner.parse(data, None, d, policy)
        data = questioner_script(request)
        data['tasks'][0]['stimulus'] = ''
        with self.assertRaises(ModelOutputError):
            questioner.parse(data, None, d, policy)
        with self.assertRaises(ValueError):
            AuthoringPolicy(kinds=('riddle',))

    def test_unknown_bloom_level_is_rejected(self):
        d, policy = deck(), AuthoringPolicy()
        request = questioner.build_request(None, d.slides, policy, language='en', prompts=DEFAULT_PROMPTS)
        data = questioner_script(request)
        data['tasks'][0]['bloom'] = 'memorize'
        with self.assertRaises(ModelOutputError):
            questioner.parse(data, None, d, policy)


class CriticTests(unittest.TestCase):
    def test_passed_is_derived_from_the_four_checks(self):
        verdict = critic.parse({'bloom_ok': True, 'own_words_ok': True, 'diagnostic_ok': False, 'grounded_ok': True, 'passed': True, 'feedback': 'x'})
        self.assertFalse(verdict.passed)
        with self.assertRaises(ModelOutputError):
            critic.parse({'bloom_ok': 'yes', 'own_words_ok': True, 'diagnostic_ok': True, 'grounded_ok': True})
        with self.assertRaises(ModelOutputError):
            critic.parse({'bloom_ok': True, 'own_words_ok': True, 'diagnostic_ok': False,
                          'grounded_ok': True, 'feedback': ''})
        long_feedback = 'Specific revision guidance. ' * 120
        verdict = critic.parse({'bloom_ok': True, 'own_words_ok': True, 'diagnostic_ok': False,
                                'grounded_ok': False, 'feedback': long_feedback})
        self.assertFalse(verdict.passed)
        self.assertEqual(verdict.feedback, long_feedback.strip())


class AssessorTests(unittest.TestCase):
    def test_label_cannot_exceed_the_criteria(self):
        t = task()
        answer = 'Vectors on the line stay the same, the perpendicular part is removed.'
        result = assessor.parse(assessment('understood', quote='stay the same', statuses=('met', 'missing')), t, answer)
        self.assertIs(result.label, Label.PARTIAL)
        result = assessor.parse(assessment('understood', quote='stay the same'), t, answer)
        self.assertIs(result.label, Label.UNDERSTOOD)

    def test_misconception_needs_an_anticipated_id_and_a_quote(self):
        t = task()
        answer = 'The perpendicular direction flips, so the eigenvalue is -1.'
        result = assessor.parse(assessment('misconception', quote='flips', misconception='m1', statuses=('missing', 'incorrect')), t, answer)
        self.assertEqual(result.misconception_id, 'm1')
        self.assertEqual(result.quote, 'flips')
        with self.assertRaises(ModelOutputError):
            assessor.parse(assessment('misconception', quote='reverses', misconception='m1', statuses=('missing', 'incorrect')), t, answer)
        result = assessor.parse(assessment('misconception', quote='flips', misconception='m9', statuses=('missing', 'incorrect')), t, answer)
        self.assertIsNone(result.misconception_id)

    def test_criteria_count_and_nonattempt(self):
        t = task()
        with self.assertRaises(ModelOutputError):
            assessor.parse(assessment('partial', statuses=('met',)), t, 'answer text that is long enough')
        result = assessor.parse(assessment('nonattempt', statuses=('missing', 'missing')), t, 'just tell me the answer please')
        self.assertIs(result.label, Label.NONATTEMPT)
        request = assessor.build_request(t, deck().slides, (), 'my answer', language='en', prompts=DEFAULT_PROMPTS)
        self.assertNotIn('reference_answer', request_data(request)['task'])

    def test_legacy_checks_match_the_classroom_contract(self):
        legacy = {'question': 'q', 'checks': [{'label': 'a', 'expected': 'x'}, {'label': 'b', 'expected': 'y'}]}
        text = json.dumps({'checks': [{'index': 0, 'status': 'correct', 'quote': 'yes'}, {'index': 1, 'status': 'missing', 'quote': ''}]})
        feedback, state = assessor.parse_legacy_checks(text, legacy, 'yes indeed')
        self.assertEqual(state, 'partial')
        self.assertEqual(feedback[0]['label'], 'a')
        with self.assertRaises(ModelOutputError):
            assessor.parse_legacy_checks(json.dumps({'checks': [{'index': 0, 'status': 'correct', 'quote': 'no'}, {'index': 1, 'status': 'missing', 'quote': ''}]}), legacy, 'yes indeed')


class TutorTests(unittest.TestCase):
    def test_hint_leak_and_repeat_guards(self):
        t = task()
        hint = tutor.parse_hint({'hint': 'Look at page 1: what happens to the perpendicular direction?', 'kind': 'evidence'}, t, 1)
        self.assertEqual((hint.index, hint.kind), (1, 'evidence'))
        with self.assertRaises(ModelOutputError):
            tutor.parse_hint({'hint': t.reference_answer}, t, 2)
        with self.assertRaises(ModelOutputError):
            tutor.parse_hint({'hint': hint.text}, t, 2, [Hint(1, hint.text)])
        self.assertEqual(tutor.parse_explanation({'explanation': 'Because ...'}).source, 'tutor')


if __name__ == '__main__':
    unittest.main()
