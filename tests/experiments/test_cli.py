import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from slidemate.cli import main

ROOT = Path(__file__).resolve().parents[2]


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_mock_config_runs_end_to_end_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'SLIDEMATE_RESULTS': tmp, 'SLIDEMATE_CACHE': str(Path(tmp) / 'cache')}):
                code, out, _ = self.run_cli('run', '--config', str(ROOT / 'experiments/configs/ci_mock.json'), '--no-cache')
                self.assertEqual(code, 0, out)
                result = json.loads(out.strip().splitlines()[-1])
                self.assertEqual(result['done'], 4)
                code, report, _ = self.run_cli('report', result['run_dir'])
                self.assertEqual(code, 0)
                self.assertIn('Generation quality', report)
                code, out, _ = self.run_cli('run', '--config', str(ROOT / 'experiments/configs/ci_mock.json'), '--dry-run')
                self.assertEqual(code, 0)
                self.assertEqual(len(out.strip().splitlines()), 4)

    def test_eval_smoke_and_prompt_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'SLIDEMATE_RESULTS': tmp, 'SLIDEMATE_DATA': tmp}):
                code, out, _ = self.run_cli('eval', 'assessment_agreement', '--smoke')
                self.assertEqual(code, 0, out)
                run_dir = Path(json.loads(out.strip().splitlines()[-1])['run_dir'])
                self.assertEqual(json.loads((run_dir / 'metrics.json').read_text())['assessment_agreement']['records'], 4)
                code, out, _ = self.run_cli('prompts', '--verify')
                self.assertEqual(code, 0)
                self.assertIn('curator.v1.txt', out)
                code, _, err = self.run_cli('eval', 'no_such_experiment')
                self.assertEqual(code, 2)
                self.assertIn('No experiment config', err)

    def test_dataset_validation_errors_are_reported_without_tracebacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.jsonl'
            bad.write_text('{"id": "x"}\n')
            code, _, err = self.run_cli('dataset', 'validate', '--input', str(bad))
            self.assertEqual(code, 2)
            self.assertIn('Invalid dataset row 1', err)
            self.assertNotIn('Traceback', err)


if __name__ == '__main__':
    unittest.main()
