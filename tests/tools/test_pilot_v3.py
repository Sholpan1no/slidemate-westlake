import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('pilot_v3', ROOT/'tools/pilot_slidemate_ten_v3.py')
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
from slidemate.llm.base import ProviderError
from tests.core.test_budgeted import scenario
from tests.core.support import request_data


class PilotV3Tests(unittest.TestCase):
    def test_preflight_is_offline_without_credentials(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(pilot, 'build_provider') as build, patch('sys.argv', ['pilot','--preflight']), contextlib.redirect_stdout(io.StringIO()) as out:
            pilot.main()
        build.assert_not_called()
        self.assertEqual(json.loads(out.getvalue())['status'], 'offline_preflight_passed')

    def test_full_mock_run_and_fixed_input_repeat_record_every_slot_and_request(self):
        deck, provider = scenario(3, fail='c2')
        original_complete = provider.complete
        def complete(request):
            # The fixture lecture is replaced only for this offline runner integration test.
            response = original_complete(request)
            if request.tag == 'curator':
                from dataclasses import replace
                data = json.loads(response.text)
                for c in data['concepts']:
                    c.update(context_pages=[c['page']], context_rationale='Source supports rule application.')
                return replace(response, text=json.dumps(data))
            return response
        provider.complete = complete
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/'first'
            with patch.dict(os.environ, {'SLIDEMATE_API_KEY':'test-only'}), patch.object(pilot, 'read_deck', return_value=deck), patch.object(pilot, 'build_provider', return_value=provider), patch('slidemate.core.coverage.validate_inventory'), patch('slidemate.core.coverage.coverage_report', return_value={'provisional':True}), patch('sys.argv',['pilot','--output',str(output)]), contextlib.redirect_stdout(io.StringIO()):
                pilot.main()
            items = json.loads((output/'items.json').read_text())
            self.assertEqual(len(items),10)
            self.assertEqual(json.loads((output/'items.partial.json').read_text()), items)
            self.assertTrue(any(x['status']=='error' for x in items))
            requests = [json.loads(x) for x in (output/'requests.private.jsonl').read_text().splitlines()]
            calls = [json.loads(x) for x in (output/'calls.private.jsonl').read_text().splitlines()]
            self.assertEqual([x['request_sha'] for x in requests], [x['request_sha'] for x in calls])
            self.assertTrue(any(x['status']=='error' for x in calls))
            repeat = Path(directory)/'repeat'
            before = provider.counts['curator']
            with patch.dict(os.environ, {'SLIDEMATE_API_KEY':'test-only'}), patch.object(pilot,'read_deck',return_value=deck), patch.object(pilot,'build_provider',return_value=provider), patch('slidemate.core.coverage.validate_inventory'), patch('slidemate.core.coverage.coverage_report',return_value={}), patch('sys.argv',['pilot','--repeat-from',str(output),'--output',str(repeat)]), contextlib.redirect_stdout(io.StringIO()):
                pilot.main()
            self.assertEqual(provider.counts['curator'],before)
            self.assertEqual((output/'allocation.json').read_bytes(),(repeat/'allocation.json').read_bytes())
            self.assertEqual(len(json.loads((repeat/'items.json').read_text())),10)
            changed = json.loads((output/'catalog.json').read_text())
            changed['concepts'][0]['objective'] = 'A different goal'
            (output/'catalog.json').write_text(json.dumps(changed))
            with patch.object(pilot,'read_deck',return_value=deck), patch('sys.argv',['pilot','--preflight','--repeat-from',str(output)]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pilot.main()
            with patch('sys.argv',['pilot','--output',str(output)]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pilot.main()

    def test_provider_setup_failure_is_preserved_in_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'failed'
            with patch.dict(os.environ, {'SLIDEMATE_API_KEY':'test-only'}), patch.object(pilot,'build_provider',side_effect=ProviderError('setup failed')), patch('sys.argv',['pilot','--output',str(output)]), self.assertRaises(ProviderError):
                pilot.main()
            self.assertEqual(json.loads((output/'manifest.json').read_text())['status'],'failed')
