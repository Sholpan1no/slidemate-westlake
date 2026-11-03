import unittest
from pathlib import Path

from slidemate.experiments.evalset import load_lecture, load_lectures, parse_instructor

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures' / 'decks' / 'demo'


class EvalSetTests(unittest.TestCase):
    def test_fixture_lecture_loads_with_instructor_data_and_archive(self):
        lecture = load_lecture(FIXTURE)
        self.assertEqual(lecture.id, 'demo')
        self.assertEqual([c.id for c in lecture.instructor.concepts], ['proj', 'refl'])
        self.assertEqual(len(lecture.instructor.held_out_for('proj')), 2)
        self.assertEqual(lecture.instructor.held_out_for('proj', 'transfer')[0].id, 'h2')
        self.assertEqual([m.id for m in lecture.instructor.misconceptions_for('proj')], ['m1', 'm2'])
        self.assertEqual(len(lecture.archived('notebooklm')), 2)
        self.assertEqual(len(load_lectures([str(FIXTURE.parent / '*')])), 1)

    def test_instructor_validation(self):
        with self.assertRaises(ValueError):
            parse_instructor({'concepts': [{'id': 'a', 'title': 'A'}], 'held_out': [{'id': 'h', 'concept_id': 'zzz', 'kind': 'retention', 'question': 'q', 'reference_answer': 'r'}]})
        with self.assertRaises(ValueError):
            parse_instructor({'concepts': [{'id': 'a', 'title': 'A'}], 'held_out': [{'id': 'h', 'concept_id': 'a', 'kind': 'bonus', 'question': 'q', 'reference_answer': 'r'}]})
        with self.assertRaises(FileNotFoundError):
            load_lectures([str(FIXTURE.parent / 'missing')])


if __name__ == '__main__':
    unittest.main()
