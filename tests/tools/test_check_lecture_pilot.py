import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('pilot_gate', Path(__file__).resolve().parents[2]/'tools/check_lecture_pilot.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class PilotGateTest(unittest.TestCase):
    def test_rejects_partial_and_flagged_banks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'lecture').mkdir()
            (root/'config.json').write_text(json.dumps({'budget': 2}))
            good = {'status': 'ok', 'task': {'question': 'Q', 'reference_answer': 'A'}}
            for items, expected in (([good], 1), ([good, {'status': 'flagged', 'task': good['task']}], 1),
                                    ([good, good], 0), ([good, {'status': 'ok', 'task': None}], 1)):
                with self.subTest(items=items):
                    (root/'lecture/items.json').write_text(json.dumps(items))
                    self.assertEqual(gate.check(root, 'lecture'), expected)
