"""Spec-driven construction, wrapping order, and the package boundary rules."""
import tempfile
import unittest
from pathlib import Path

import slidemate.llm as llm
from slidemate.llm.base import Provider
from slidemate.llm.cache import CachedProvider
from slidemate.llm.factory import build_provider, wrap_provider
from slidemate.llm.mock import MockProvider
from slidemate.llm.openai_compat import OpenAICompatProvider
from slidemate.llm.recorder import RecordingProvider
from slidemate.llm.responses import ResponsesProvider
from slidemate.llm.retry import RetryPolicy

from .fakes import request

ENV = {'MY_KEY': 'SECRET-FROM-ENV', 'UNRELATED': 'x'}


class FactoryTests(unittest.TestCase):
    def test_build_openai_compat(self):
        spec = {'kind': 'openai_compat', 'base_url': 'https://gw.example/v1/', 'model': 'qwen', 'api_key_env': 'MY_KEY',
                'timeout_s': 30, 'supports_json_mode': False, 'text_only': True, 'extra_body': {'top_k': 5},
                'name': 'campus', 'retry': {'max_attempts': 2, 'jitter': False}}
        p = build_provider(spec, env=ENV)
        self.assertIsInstance(p, OpenAICompatProvider)
        self.assertIsInstance(p, Provider)
        self.assertEqual(p.describe(), {'kind': 'openai_compat', 'name': 'campus', 'base_url': 'https://gw.example/v1',
                                        'model': 'qwen', 'timeout_s': 30.0, 'supports_json_mode': False, 'text_only': True,
                                        'extra_body': {'top_k': 5}})
        self.assertEqual(p.retry, RetryPolicy(max_attempts=2, jitter=False))
        self.assertEqual(p._api_key, 'SECRET-FROM-ENV')
        self.assertNotIn('SECRET-FROM-ENV', repr(p.describe()))

    def test_missing_key_env_means_no_key(self):
        p = build_provider({'kind': 'openai_compat', 'base_url': 'http://localhost:8000/v1', 'model': 'local',
                            'api_key_env': 'ABSENT'}, env=ENV)
        self.assertEqual(p._api_key, '')
        self.assertEqual(p.retry, RetryPolicy())
        p = build_provider({'kind': 'openai_compat', 'base_url': 'http://localhost:8000/v1', 'model': 'local'}, env={})
        self.assertEqual(p._api_key, '')

    def test_build_responses(self):
        p = build_provider({'kind': 'responses', 'api_base': 'https://api.example/v1', 'model': 'gpt-x', 'api_key_env': 'MY_KEY'}, env=ENV)
        self.assertIsInstance(p, ResponsesProvider)
        self.assertEqual(p.describe(), {'kind': 'responses', 'name': 'openai-responses', 'api_base': 'https://api.example/v1',
                                        'model': 'gpt-x', 'timeout_s': 90.0})
        self.assertEqual(p._api_key, 'SECRET-FROM-ENV')
        self.assertEqual(p.retry, RetryPolicy(max_attempts=1))

    def test_build_mock(self):
        p = build_provider({'kind': 'mock', 'script': {'curator': ['a', 'b'], 'critic': 'ok'}, 'model': 'stub-1'}, env={})
        self.assertIsInstance(p, MockProvider)
        self.assertEqual([p.complete(request(tag='curator')).text for _ in range(3)], ['a', 'b', 'b'])
        self.assertEqual(p.complete(request(tag='critic')).model, 'stub-1')
        self.assertEqual(build_provider({'kind': 'mock'}, env={}).model, 'mock-model')

    def test_rejects_bad_specs(self):
        for spec in ({'kind': 'anthropic', 'model': 'x'}, {'model': 'x'}, {},
                     {'kind': 'openai_compat', 'base_url': 'http://h/v1'},
                     {'kind': 'responses', 'api_base': 'http://h/v1', 'model': ''},
                     {'kind': 'openai_compat', 'model': 'm'}, {'kind': 'responses', 'model': 'm'}):
            with self.assertRaises(ValueError, msg=spec):
                build_provider(spec, env=ENV)

    def test_wrap_provider_order_and_skipping(self):
        tmp = Path(tempfile.mkdtemp(prefix='slidemate-wrap-'))
        self.addCleanup(self._rm, tmp)
        mock = MockProvider({'*': 'x'})
        full = wrap_provider(mock, cache_dir=tmp / 'cache', shard='s1', record_path=tmp / 'calls.jsonl', run_id='r1',
                             item_context=lambda: 'item', store_text=True)
        self.assertIsInstance(full, RecordingProvider)
        self.assertIsInstance(full.inner, CachedProvider)
        self.assertIs(full.inner.inner, mock)
        self.assertEqual((full.inner.shard, full.run_id, full.store_text, full.inner.enabled), ('s1', 'r1', True, True))
        self.assertTrue(full.complete(request()).text == 'x' and full.complete(request()).cached)
        only_cache = wrap_provider(mock, cache_dir=tmp / 'cache2')
        self.assertIsInstance(only_cache, CachedProvider)
        self.assertIs(only_cache.inner, mock)
        only_record = wrap_provider(mock, record_path=tmp / 'calls2.jsonl', run_id='r2')
        self.assertIsInstance(only_record, RecordingProvider)
        self.assertIs(only_record.inner, mock)
        self.assertIs(wrap_provider(mock), mock)

    def _rm(self, tmp):
        for path in sorted(tmp.rglob('*'), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        tmp.rmdir()

    def test_public_exports(self):
        for name in ('GenerationParams', 'Message', 'Request', 'Response', 'Usage', 'ProviderError', 'Provider',
                     'RetryPolicy', 'run_with_retry', 'OpenAICompatProvider', 'ResponsesProvider', 'extract_output_text',
                     'MockProvider', 'CachedProvider', 'RecordingProvider', 'build_provider', 'wrap_provider'):
            self.assertIn(name, llm.__all__)
            self.assertTrue(hasattr(llm, name), name)

    def test_package_boundary(self):
        package = Path(llm.__file__).parent
        for path in sorted(package.glob('*.py')):
            source = path.read_text(encoding='utf-8')
            for forbidden in ('os.environ', 'slidemate.app', 'sqlite3', 'http.server', 'from os import environ'):
                self.assertNotIn(forbidden, source, f'{path.name} must not use {forbidden}')


if __name__ == '__main__':
    unittest.main()
