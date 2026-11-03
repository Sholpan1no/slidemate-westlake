"""One ledger line per call, errors included, without key material."""
import contextvars
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from slidemate.llm.base import ProviderError
from slidemate.llm.cache import CachedProvider
from slidemate.llm.mock import MockProvider
from slidemate.llm.openai_compat import OpenAICompatProvider
from slidemate.llm.recorder import RecordingProvider
from slidemate.llm.retry import RetryPolicy

from .fakes import SECRET_KEY, FakeOpener, chat_reply, http_error, image, request

FIELDS = {'ts', 'run_id', 'item_id', 'tag', 'provider', 'model', 'request_sha', 'prompt_sha', 'image_shas', 'params',
          'latency_ms', 'usage', 'cached', 'attempts', 'status', 'error_kind', 'error_message', 'response_sha', 'text_chars'}


def lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line]


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='slidemate-rec-'))
        self.addCleanup(self._cleanup)
        self.path = self.tmp / 'runs' / 'r1' / 'calls.jsonl'

    def _cleanup(self):
        for path in sorted(self.tmp.rglob('*'), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        self.tmp.rmdir()

    def test_one_line_per_call_including_errors(self):
        def fail(req):
            raise ProviderError('scripted outage', retryable=True, kind='timeout')
        inner = MockProvider({'curator': 'catalog text', 'bad': fail}, model='fake-7b', latency_ms=5)
        rec = RecordingProvider(inner, self.path, run_id='r1')
        img = image()
        rec.complete(request('Q', images=(img,), temperature=0.3))
        with self.assertRaises(ProviderError):
            rec.complete(request(tag='bad'))
        ok, err = lines(self.path)
        self.assertEqual(set(ok), FIELDS)
        self.assertEqual(set(err), FIELDS)
        self.assertEqual((ok['status'], ok['run_id'], ok['tag'], ok['provider'], ok['model']), ('ok', 'r1', 'curator', 'mock', 'fake-7b'))
        self.assertEqual((ok['request_sha'], ok['prompt_sha']), (request('Q', images=(img,), temperature=0.3).fingerprint(), request().prompt_sha()))
        self.assertEqual(ok['image_shas'], [img.sha256])
        self.assertEqual(ok['params']['temperature'], 0.3)
        self.assertEqual((ok['latency_ms'], ok['cached'], ok['attempts']), (5, False, 1))
        self.assertEqual((ok['error_kind'], ok['error_message']), (None, None))
        self.assertEqual((ok['response_sha'], ok['text_chars']), (hashlib.sha256(b'catalog text').hexdigest(), 12))
        self.assertNotIn('text', ok)
        self.assertIsNone(ok['item_id'])
        self.assertTrue(ok['ts'].endswith('+00:00'))
        self.assertEqual((err['status'], err['error_kind'], err['error_message'], err['tag']), ('error', 'timeout', 'scripted outage', 'bad'))
        self.assertEqual((err['response_sha'], err['text_chars'], err['usage'], err['cached']), (None, None, None, False))
        self.assertEqual(err['model'], 'fake-7b')
        self.assertGreaterEqual(err['latency_ms'], 0)

    def test_cached_flag_from_cached_provider(self):
        inner = MockProvider({'*': 'x'})
        rec = RecordingProvider(CachedProvider(inner, self.tmp / 'cache'), self.path, run_id='r1')
        rec.complete(request())
        rec.complete(request())
        self.assertEqual([entry['cached'] for entry in lines(self.path)], [False, True])
        self.assertEqual([entry['provider'] for entry in lines(self.path)], ['mock', 'mock'])

    def test_no_key_in_any_line(self):
        opener = FakeOpener(http_error(401, body=b'SENSITIVE ' + SECRET_KEY.encode()), chat_reply('fine ' + 'x' * 10))
        inner = OpenAICompatProvider('https://gw.example/v1', 'qwen', SECRET_KEY, opener=opener, retry=RetryPolicy(max_attempts=1))
        rec = RecordingProvider(inner, self.path, run_id='r1', store_text=True)
        with self.assertRaises(ProviderError):
            rec.complete(request())
        rec.complete(request())
        raw = self.path.read_text(encoding='utf-8')
        self.assertNotIn(SECRET_KEY, raw)
        self.assertNotIn('SENSITIVE', raw)
        err, ok = lines(self.path)
        self.assertEqual((err['status'], err['error_kind'], err['attempts'], err['model']), ('error', 'auth', 1, 'qwen'))
        self.assertEqual((ok['status'], ok['attempts'], ok['provider']), ('ok', 1, 'openai-compat'))

    def test_store_text(self):
        inner = MockProvider({'*': 'the answer'})
        RecordingProvider(inner, self.path, run_id='r1', store_text=True).complete(request())
        RecordingProvider(inner, self.path, run_id='r1', store_text=False).complete(request())
        with_text, without = lines(self.path)
        self.assertEqual(with_text['text'], 'the answer')
        self.assertNotIn('text', without)
        self.assertEqual(with_text['response_sha'], without['response_sha'])

    def test_item_context_contextvar_and_callable(self):
        inner = MockProvider({'*': 'x'})
        var = contextvars.ContextVar('item')
        rec = RecordingProvider(inner, self.path, run_id='r1', item_context=var)
        rec.complete(request())
        var.set('deck-7/slide-3')
        rec.complete(request())
        RecordingProvider(inner, self.path, run_id='r2', item_context=lambda: 'callable-item').complete(request())
        self.assertEqual([entry['item_id'] for entry in lines(self.path)], [None, 'deck-7/slide-3', 'callable-item'])
        self.assertEqual([entry['run_id'] for entry in lines(self.path)], ['r1', 'r1', 'r2'])

    def test_unexpected_exception_logged_and_reraised(self):
        def boom(req):
            raise RuntimeError('bug in script')
        rec = RecordingProvider(MockProvider({'*': boom}), self.path, run_id='r1')
        with self.assertRaises(RuntimeError):
            rec.complete(request())
        (entry,) = lines(self.path)
        self.assertEqual((entry['status'], entry['error_kind'], entry['error_message'], entry['attempts']), ('error', 'RuntimeError', 'bug in script', None))

    def test_passthrough_and_parent_dirs(self):
        inner = MockProvider({'*': 'x'}, name='stub', model='m')
        rec = RecordingProvider(inner, self.path, run_id='r1')
        self.assertTrue(self.path.parent.is_dir())
        self.assertEqual((rec.name, rec.describe()), ('stub', inner.describe()))
        self.assertTrue(rec.health())
        self.assertTrue(rec.health(timeout_s=1.0))


if __name__ == '__main__':
    unittest.main()
