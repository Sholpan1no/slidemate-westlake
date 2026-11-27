import json
import unittest
from slidemate.core.agents.base import call_json, json_request
from slidemate.core.agents import curator
from slidemate.core.policy import AuthoringPolicy
from slidemate.llm.base import Response
from .support import CURATOR_OK, deck


class SchemaRepairTests(unittest.TestCase):
    def test_retry_receives_invalid_quote_and_preserves_source(self):
        bad = json.loads(json.dumps(CURATOR_OK))
        bad['concepts'][0]['evidence'][0]['quote'] = 'Image-only heading'
        requests = []
        class Provider:
            def complete(self, request):
                requests.append(request)
                return Response(json.dumps(bad if len(requests) == 1 else CURATOR_OK), 'test')
        request = json_request('source-grounded', {'source': 'unchanged'}, tag='curator')
        result, responses = call_json(Provider(), request, retries=1,
                                     parse=lambda d: curator.parse(d, deck(), AuthoringPolicy()))
        self.assertEqual(len(result.concepts), 2)
        self.assertEqual(len(responses), 2)
        self.assertEqual(requests[1].messages[0], request.messages[0])
        self.assertEqual(requests[1].system, request.system)
        self.assertIn('Image-only heading', requests[1].messages[-1].text)
        self.assertIn('page 1', requests[1].messages[-1].text)
        self.assertEqual(json.loads(requests[1].messages[-2].text), bad)

    def test_retry_receives_all_bad_spans_across_concepts(self):
        bad = json.loads(json.dumps(CURATOR_OK))
        bad['concepts'][0]['evidence'] = [
            {'page': 1, 'quote': 'missing alpha'},
            {'page': 1, 'quote': 'missing beta'}]
        bad['concepts'][1]['evidence'] = [{'page': 2, 'quote': 'missing gamma'}]
        requests = []
        class Provider:
            def complete(self, request):
                requests.append(request)
                return Response(json.dumps(bad if len(requests) == 1 else CURATOR_OK), 'test')
        result, _ = call_json(Provider(), json_request('source', {}, tag='curator'),
                             parse=lambda d: curator.parse(d, deck(), AuthoringPolicy()), retries=1)
        self.assertEqual(len(result.concepts), 2)
        self.assertEqual(len(requests), 2)
        for text in ('missing alpha', 'missing beta', 'missing gamma',
                     'concept[1].evidence[2]', 'concept[2].evidence[1]'):
            self.assertIn(text, requests[1].messages[-1].text)

    def test_pdf_ligature_and_saved_curator_responses(self):
        from pathlib import Path
        from slidemate.core.ingest import read_deck
        from slidemate.core.errors import ModelOutputError
        from slidemate.core.validation import quote_in
        self.assertTrue(quote_in('Electric currents that flow', 'Electric currents that ﬂow'))
        root = Path('artifacts/beijing_normal_uni_104_slidemate_03/beijing_normal_uni')
        if not root.exists():
            self.skipTest('Private pilot evidence is local only')
        saved_deck = read_deck(root / 'inputs')
        config = json.loads(Path('experiments/configs/beijing_normal_uni_104_slidemate_v2.json').read_text())
        policy = AuthoringPolicy(**config['policy'])
        rows = [json.loads(line) for line in (root / 'calls.private.jsonl').read_text().splitlines()]
        with self.assertRaises(ModelOutputError):
            curator.parse(json.loads(rows[0]['text']), saved_deck, policy)
        self.assertEqual(len(curator.parse(json.loads(rows[1]['text']), saved_deck, policy).concepts), 10)
