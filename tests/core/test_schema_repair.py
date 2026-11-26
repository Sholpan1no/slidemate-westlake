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
