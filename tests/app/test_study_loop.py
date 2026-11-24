import json
from pathlib import Path
import tempfile
import unittest

from slidemate.app.classroom.improvements import Improvements
from slidemate.app.classroom.learning import Learning
from slidemate.app.classroom.state import Classroom, ClassroomError
from slidemate.app.classroom.study_loop import StudyLoop


def reviewed_concepts():
    return [
        {'id': 'scale', 'title': 'Determinant scaling', 'objective': 'Explain row scaling', 'page': 1,
         'source': 'Scaling all three rows by two scales the determinant by eight.',
         'tasks': [
             {'id': 'scale-apply', 'kind': 'apply', 'question': 'Double every row. Explain the determinant change.',
              'answer': 'Each of three rows contributes a factor of two, giving 2^3 = 8.',
              'hints': ['Which rows change?', 'Apply the row scaling rule to each changed row.'],
              'checks': [{'label': 'Rows', 'expected': 'All three rows contribute a factor.'}]},
             {'id': 'scale-explain', 'kind': 'explain', 'question': 'Why does scaling every row multiply the determinant?',
              'answer': 'The determinant is linear in each row.',
              'hints': ['Recall linearity in one row.', 'Apply it three times.'],
              'checks': [{'label': 'Linearity', 'expected': 'The answer uses linearity.'}]},
         ]},
        {'id': 'eigen', 'title': 'Eigenvalues', 'objective': 'Explain eigenvalues', 'page': 2,
         'source': 'An eigenvalue records the scale applied to an eigenvector.',
         'tasks': [
             {'id': 'eigen-counterexample', 'kind': 'counterexample', 'question': 'Give a counterexample to arbitrary scaling.',
              'answer': 'A vector that is not an eigenvector changes direction.',
              'hints': ['Use a vector outside an eigenspace.', 'Check its direction after multiplication.'],
              'checks': [{'label': 'Direction', 'expected': 'The answer distinguishes direction.'}]},
         ]},
    ]


class StudyLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / 'deck.html'
        self.source.write_text(
            '<main><section class="slide" data-title="Determinants">'
            'Scaling all three rows by two scales the determinant by eight.</section>'
            '<section class="slide" data-title="Eigenvalues">'
            'An eigenvalue records the scale applied to an eigenvector.</section></main>',
            encoding='utf-8')
        self.classroom = Classroom(Path(self.tmp.name) / 'data', 'study-test', 'deck', ['Determinants', 'Eigenvalues'])
        self.teacher = self.classroom.post('login', {'password': 'study-test'})['_cookie']
        self.room = self.classroom.post('create', {'title': 'Study'}, self.teacher)['room']
        self.token = self.classroom.post('join', {'room': self.room})['token']
        self.learning = Learning(self.classroom, Improvements(self.classroom, self.source, None).deck,
                                 lambda *args: json.dumps({'checks': [{'index': 0, 'status': 'missing', 'quote': ''}]}))
        self.revision = self.learning.public()['revision']
        self.learning.teacher('save', {'revision': self.revision, 'concepts': reviewed_concepts(),
                                       'reviewed': True, 'baseVersion': ''}, self.teacher)
        self.loop = StudyLoop(self.classroom, self.learning, Improvements(self.classroom, self.source, None).deck)

    def session(self, **overrides):
        data = dict(course_id='course-1', lecture_id='lecture-1', source_revision=self.revision,
                    raw_question_consent=True, report_consent=True)
        data.update(overrides)
        return self.loop.action('start_session', data, room=self.room, token=self.token)

    def signal(self, session, **overrides):
        data = dict(session_id=session['session_id'], lecture_id=session['lecture_id'],
                    source_revision=session['source_revision'], question='Why does this happen?')
        data.update(overrides)
        return self.loop.action('signal', data, room=self.room, token=self.token)

    def test_revision_consent_and_unresolved_mapping(self):
        with self.assertRaises(ClassroomError):
            self.session(source_revision='0' * 64)
        session = self.session(raw_question_consent=False, report_consent=True)
        signal = self.signal(session, question='What is this?', concept_id='missing', confidence=1.0)
        self.assertTrue(signal['unresolved'])
        self.assertFalse(signal['has_raw_question'])
        with self.classroom.db() as db:
            row = dict(db.execute('SELECT * FROM question_signals').fetchone())
        self.assertIsNone(row['raw_question'])
        self.assertTrue(row['private_ref'])
        with self.assertRaises(ClassroomError):
            self.loop.action('signal', dict(session_id=session['session_id'], lecture_id='other',
                                            source_revision=self.revision, question='x'),
                              room=self.room, token=self.token)

    def test_repeated_questions_count_and_quiz_selection_links_reviewed_items(self):
        session = self.session()
        first = self.signal(session, question='Tell me about determinant scaling', concept_id='scale', pattern='row scaling')
        second = self.signal(session, question='Again, why does determinant scaling work?', concept_id='scale', pattern='row scaling')
        unresolved = self.signal(session, question='Tell me about an unsupported topic', concept_id='unknown')
        self.assertTrue(unresolved['unresolved'])
        result = self.loop.action('request_quiz', dict(session_id=session['session_id'], lecture_id='lecture-1',
                                                       source_revision=self.revision, requested_count=3),
                                  owner='student', room=self.room, token=self.token)
        self.assertEqual(result['status'], 'selected')
        self.assertEqual([item['item_kind'] for item in result['selections']], ['apply', 'explain'])
        for item in result['selections']:
            self.assertIsNone(item['practice']['answer'])
            self.assertNotIn('checks', json.dumps(item))
            self.assertNotIn('reference_answer', json.dumps(item))
            self.assertTrue(item['question_signal_ids'])
        with self.classroom.db() as db:
            linked = db.execute('SELECT signal_ids FROM quiz_selections').fetchone()['signal_ids']
        self.assertIn(first['question_id'], linked)
        self.assertIn(second['question_id'], linked)

    def test_empty_and_unmatched_sessions_are_deterministic(self):
        empty = self.session()
        result = self.loop.action('quiz', dict(session_id=empty['session_id'], lecture_id='lecture-1',
                                               source_revision=self.revision), owner='student',
                                  room=self.room, token=self.token)
        self.assertEqual(result['status'], 'no_matching_reviewed_questions')
        unknown = self.session(lecture_id='lecture-2')
        self.signal(unknown, question='Unmatched', concept_id='nope')
        result = self.loop.action('quiz', dict(session_id=unknown['session_id'], lecture_id='lecture-2',
                                               source_revision=self.revision), owner='student',
                                  room=self.room, token=self.token)
        self.assertEqual(result['status'], 'no_matching_reviewed_questions')

    def test_report_is_revision_scoped_deterministic_and_redacts_private_examples(self):
        first = self.session()
        self.signal(first, question='Why scaling?', concept_id='scale', pattern='row scaling')
        second_token = self.classroom.post('join', {'room': self.room})['token']
        second = self.loop.action('start', dict(course_id='course-1', lecture_id='lecture-1',
                                                source_revision=self.revision, raw_question_consent=True,
                                                report_consent=True), room=self.room, token=second_token)
        self.loop.action('signal', dict(session_id=second['session_id'], lecture_id='lecture-1',
                                       source_revision=self.revision, question='Eigen?', concept_id='eigen'),
                         room=self.room, token=second_token)
        data = dict(lecture_id='lecture-1', source_revision=self.revision, include_examples=True)
        report_a = self.loop.action('report', data, room=self.room, teacher=self.teacher)
        report_b = self.loop.action('report', data, room=self.room, teacher=self.teacher)
        self.assertEqual(report_a, report_b)
        report = report_a['json']
        self.assertEqual(report['unique_students'], 2)
        self.assertEqual([row['concept_id'] for row in report['concepts']], ['eigen', 'scale'])
        self.assertEqual(report['linked_pages'], [1, 2])
        self.assertIn('row scaling', json.dumps(report))
        self.assertIn('| Concept | Student questions | Pages |', report_a['markdown'])
        private = self.session(lecture_id='lecture-private', raw_question_consent=False, report_consent=True)
        self.signal(private, question='PRIVATE QUESTION', concept_id='scale')
        private_report = self.loop.action('report', dict(lecture_id='lecture-private', source_revision=self.revision,
                                                         include_examples=True), room=self.room, teacher=self.teacher)
        self.assertEqual(private_report['json']['examples'], [])
        self.assertNotIn('PRIVATE QUESTION', json.dumps(private_report))

    def test_outcome_cannot_store_answer_and_lecture_sessions_are_isolated(self):
        session = self.session()
        self.signal(session, concept_id='scale')
        result = self.loop.action('quiz', dict(session_id=session['session_id'], lecture_id='lecture-1',
                                               source_revision=self.revision), owner='student',
                                  room=self.room, token=self.token)
        item = result['selections'][0]
        with self.assertRaises(ClassroomError):
            self.loop.action('outcome', dict(session_id=session['session_id'], lecture_id='lecture-1',
                                             source_revision=self.revision, request_id=item['request_id'], ordinal=0,
                                             outcome={'answer': 'secret'}), room=self.room, token=self.token)
        with self.assertRaises(ClassroomError):
            self.loop.action('outcome', dict(session_id=session['session_id'], lecture_id='other',
                                             source_revision=self.revision, request_id=item['request_id'], ordinal=0,
                                             outcome={'state': 'understood'}), room=self.room, token=self.token)
        outcome = self.loop.action('outcome', dict(session_id=session['session_id'], lecture_id='lecture-1',
                                                  source_revision=self.revision, request_id=item['request_id'], ordinal=0,
                                                  outcome={'state': 'partial', 'attempts': 1}),
                                   room=self.room, token=self.token)
        self.assertEqual(outcome['outcome']['state'], 'partial')

    def test_withdrawal_deletes_signals_and_quiz_links(self):
        session = self.session()
        self.signal(session, concept_id='scale')
        self.loop.action('quiz', dict(session_id=session['session_id'], lecture_id='lecture-1',
                                      source_revision=self.revision), owner='student',
                         room=self.room, token=self.token)
        result = self.loop.action('withdraw', dict(session_id=session['session_id'], lecture_id='lecture-1',
                                                   source_revision=self.revision), room=self.room, token=self.token)
        self.assertTrue(result['deleted'])
        with self.classroom.db() as db:
            for table in ('study_sessions', 'question_signals', 'quiz_requests', 'quiz_selections'):
                self.assertEqual(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
