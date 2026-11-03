"""Scripted answers, sequences, callables, and bookkeeping of MockProvider."""
import threading
import unittest

from slidemate.llm.base import ProviderError, Request, Response
from slidemate.llm.mock import MockProvider

from .fakes import request


class MockTests(unittest.TestCase):
    def test_string_script(self):
        p = MockProvider({'curator': 'catalog'})
        response = p.complete(request(tag='curator'))
        self.assertIsInstance(response, Response)
        self.assertEqual((response.text, response.model, response.finish_reason, response.cached), ('catalog', 'mock-model', 'stop', False))

    def test_sequence_consumed_in_order_and_last_repeats(self):
        p = MockProvider({'critic': ['first', 'second']})
        self.assertEqual([p.complete(request(tag='critic')).text for _ in range(4)], ['first', 'second', 'second', 'second'])
        self.assertEqual(MockProvider({'t': ('only',)}).complete(request(tag='t')).text, 'only')

    def test_callable_receives_request(self):
        seen = []

        def answer(req):
            seen.append(req)
            return 'echo:' + req.messages[0].text
        p = MockProvider({'tutor': answer})
        self.assertEqual(p.complete(request('hint please', tag='tutor')).text, 'echo:hint please')
        self.assertIsInstance(seen[0], Request)

    def test_callable_can_raise_provider_error(self):
        def fail(req):
            raise ProviderError('scripted outage', retryable=True, kind='timeout')
        p = MockProvider({'tutor': fail})
        with self.assertRaises(ProviderError) as caught:
            p.complete(request(tag='tutor'))
        self.assertEqual(caught.exception.kind, 'timeout')
        self.assertEqual(p.counts, {'tutor': 1})

    def test_unknown_tag_raises(self):
        p = MockProvider({'curator': 'x'})
        with self.assertRaises(ProviderError) as caught:
            p.complete(request(tag='assessor'))
        self.assertEqual((caught.exception.kind, caught.exception.retryable), ('provider', False))
        self.assertEqual((p.counts, len(p.calls)), ({'assessor': 1}, 1))
        with self.assertRaises(ProviderError):
            MockProvider().complete(request())

    def test_star_fallback(self):
        p = MockProvider({'*': 'any', 'curator': 'specific'})
        self.assertEqual(p.complete(request(tag='curator')).text, 'specific')
        self.assertEqual(p.complete(request(tag='other')).text, 'any')

    def test_calls_and_counts(self):
        p = MockProvider({'*': ['a', 'b']})
        for tag in ('x', 'y', 'x', 'x'):
            p.complete(request(tag=tag))
        self.assertEqual(p.counts, {'x': 3, 'y': 1})
        self.assertEqual([r.tag for r in p.calls], ['x', 'y', 'x', 'x'])

    def test_model_name_latency_describe_health(self):
        p = MockProvider({'*': 'ok'}, model='fake-7b', name='stub', latency_ms=12)
        response = p.complete(request())
        self.assertEqual((response.model, response.latency_ms), ('fake-7b', 12))
        self.assertEqual(p.describe(), {'kind': 'mock', 'name': 'stub', 'model': 'fake-7b'})
        self.assertEqual(p.name, 'stub')
        self.assertTrue(p.health())
        self.assertTrue(p.health(timeout_s=3.0))

    def test_thread_safety(self):
        p = MockProvider({'*': ['one', 'two']})
        errors = []

        def worker():
            try:
                for _ in range(50):
                    p.complete(request(tag='t'))
            except Exception as exc:                # noqa: BLE001 - collected for the assertion
                errors.append(exc)
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual((errors, p.counts, len(p.calls)), ([], {'t': 400}, 400))


if __name__ == '__main__':
    unittest.main()
