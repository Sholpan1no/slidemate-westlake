import json
import tempfile
import unittest
from pathlib import Path

from slidemate.experiments.dataset import load_dataset, record_to_task, validate_record, write_dataset


def record(**overrides):
    base = {'id': 'r1', 'concept_id': 'c1', 'question': 'Why?', 'answer': 'Because the line is fixed.', 'language': 'en', 'kind': 'explain',
            'source': {'deck_id': 'd', 'revision': 'r', 'page': 1, 'quote': 'fixed'},
            'labels': {'annotator_a': 'understood', 'annotator_b': 'partial', 'adjudicated': 'understood', 'model': 'uncertain'},
            'provenance': {'synthetic': True}}
    base.update(overrides)
    return base


class DatasetTests(unittest.TestCase):
    def test_schema_accepts_canonical_and_legacy_labels(self):
        validate_record(record())
        validate_record(record(labels={'annotator_a': 'misconception', 'annotator_b': 'misunderstood', 'adjudicated': 'partial'}))
        with self.assertRaises(ValueError):
            validate_record(record(labels={'annotator_a': 'great', 'annotator_b': 'partial', 'adjudicated': 'partial'}))
        with self.assertRaises(ValueError):
            validate_record(record(kind='mcq'))

    def test_human_rows_need_consent(self):
        with self.assertRaises(ValueError):
            validate_record(record(provenance={'synthetic': False}))
        validate_record(record(provenance={'synthetic': False, 'consent': True, 'deidentified': True, 'ethics_reference': 'IRB-1'}))

    def test_load_and_write_under_data_dir_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'in.jsonl'
            source.write_text(json.dumps(record()) + '\n' + json.dumps(record(id='r2')) + '\n')
            records = load_dataset(source)
            self.assertEqual(len(records), 2)
            source.write_text(json.dumps(record()) + '\n' + json.dumps(record()) + '\n')
            with self.assertRaises(ValueError):
                load_dataset(source)
            with self.assertRaises(ValueError):
                write_dataset(records, Path(tmp) / 'elsewhere.jsonl', data_dir=Path(tmp) / 'data')
            target = Path(tmp) / 'data' / 'out.jsonl'
            write_dataset(records, target, data_dir=Path(tmp) / 'data')
            self.assertEqual(len(load_dataset(target)), 2)
            with self.assertRaises(FileExistsError):
                write_dataset(records, target, data_dir=Path(tmp) / 'data')

    def test_record_to_task(self):
        task = record_to_task(record(), rubric=[{'label': 'a', 'expected': 'b'}])
        self.assertEqual(task.id, 'r1')
        self.assertEqual(task.rubric[0].label, 'a')


if __name__ == '__main__':
    unittest.main()
