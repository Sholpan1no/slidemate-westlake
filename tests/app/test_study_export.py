import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from slidemate.app.study import export_study


class StudyExportTests(unittest.TestCase):
    def test_events_are_exported_with_hashed_ids_and_no_text_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'accounts.sqlite3'
            with sqlite3.connect(db) as connection:
                connection.execute('CREATE TABLE study_events (id TEXT, student TEXT, course TEXT, lecture TEXT, slide INTEGER, action TEXT, at REAL, question TEXT, answer TEXT)')
                connection.execute("INSERT INTO study_events VALUES ('e1','DEMO2026','math','l1',3,'question',1.0,'why?','because')")
                connection.execute("INSERT INTO study_events VALUES ('e2','DEMO2026','math','l1',4,'open',2.0,NULL,NULL)")
            out = Path(tmp) / 'export' / 'study.jsonl'
            summary = export_study(db, out)
            rows = [json.loads(line) for line in out.read_text().splitlines()]
            self.assertEqual(summary['rows'], {'study_events': 2})
            self.assertEqual(len(rows), 2)
            self.assertNotEqual(rows[0]['student'], 'DEMO2026')
            self.assertEqual(rows[0]['student'], rows[1]['student'])
            self.assertNotIn('question', rows[0])
            self.assertEqual(rows[0]['question_chars'], 4)
            with_text = export_study(db, Path(tmp) / 'export' / 'full.jsonl', include_text=True)
            self.assertTrue(with_text['include_text'])
            with self.assertRaises(ValueError):
                export_study(Path(tmp) / 'missing.sqlite3', out)


if __name__ == '__main__':
    unittest.main()
