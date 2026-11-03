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


class IngestCliTests(unittest.TestCase):
    @unittest.skipUnless(__import__('importlib').util.find_spec('pymupdf'), 'PyMuPDF not installed')
    def test_ingest_aligns_a_recording_transcript_to_slides(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            document = pymupdf.open()
            for text in ('Projection\nEigenvalues 1 and 0', 'Reflection\nEigenvalues 1 and -1'):
                document.new_page().insert_text((72, 72), text)
            pdf = root / 'lecture.pdf'
            document.save(pdf)
            (root / 'lecture.srt').write_text('1\n00:00:01,000 --> 00:00:04,000\nProjections first.\n\n2\n00:01:10,000 --> 00:01:12,000\nNow reflections.\n')
            (root / 'times.csv').write_text('1,0\n2,60\n')
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(['ingest', str(pdf), '--out', str(root / 'decks'), '--transcript', str(root / 'lecture.srt'),
                             '--slide-times', str(root / 'times.csv'), '--no-render'])
            self.assertEqual(code, 0, err.getvalue())
            deck = json.loads((root / 'decks' / 'lecture' / 'deck.json').read_text())
            self.assertEqual(deck['slides'][0]['transcript'], 'Projections first.')
            self.assertEqual(deck['slides'][1]['transcript'], 'Now reflections.')
