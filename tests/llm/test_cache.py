"""JSONL cache: keys, shards, replay-only mode, and never caching failures."""
import json
import tempfile
import threading
import unittest
from pathlib import Path

from slidemate.llm.base import ProviderError, Usage
from slidemate.llm.cache import CachedProvider
from slidemate.llm.mock import MockProvider

from .fakes import image, request

LINE_KEYS = {'key', 'fingerprint', 'prompt_sha', 'model', 'text', 'usage', 'finish_reason', 'latency_ms', 'ts'}


def lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line]


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='slidemate-cache-'))
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for path in sorted(self.tmp.rglob('*'), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        self.tmp.rmdir()

    def make(self, script=None, model='m1', **kw):
        inner = MockProvider(script or {'*': 'answer'}, model=model, latency_ms=40)
        return inner, CachedProvider(inner, self.tmp, **kw)

    def test_miss_then_hit(self):
        inner, cached = self.make()
        first = cached.complete(request())
        second = cached.complete(request())
        self.assertEqual(inner.counts, {'curator': 1})
        self.assertEqual((first.cached, first.latency_ms), (False, 40))
        self.assertEqual((second.cached, second.latency_ms, second.text, second.model, second.finish_reason),
                         (True, 0, 'answer', 'm1', 'stop'))
        self.assertEqual(second.usage, Usage())
        self.assertEqual(cached.name, inner.name)

    def test_line_fields_and_location(self):
        _, cached = self.make(shard='task-3')
        cached.complete(request())
        path = self.tmp / cached.slug / 'task-3.jsonl'
        self.assertTrue(path.is_file())
        (entry,) = lines(path)
        self.assertEqual(set(entry), LINE_KEYS)
        self.assertEqual((entry['key'], entry['fingerprint'], entry['prompt_sha']),
                         (cached.key_for(request()), request().fingerprint(), request().prompt_sha()))
        self.assertEqual(entry['usage'], {'prompt_tokens': None, 'completion_tokens': None, 'total_tokens': None})
        self.assertTrue(entry['ts'].endswith('+00:00'))

    def test_key_changes_with_request_and_provider(self):
        _, cached = self.make()
        base = cached.key_for(request())
        self.assertEqual(base, cached.key_for(request()))
        self.assertEqual(base, cached.key_for(request(tag='other')))     # tag is not part of the key
        variants = [request(system='Other system'), request(temperature=0.5), request('Different text'),
                    request(images=(image(),)), request(json_mode=True)]
        keys = {cached.key_for(r) for r in variants}
        self.assertEqual(len(keys), len(variants))
        self.assertNotIn(base, keys)
        self.assertNotEqual(cached.key_for(request(images=(image(),))), cached.key_for(request(images=(image(b'other'),))))
        _, other_model = self.make(model='m2')
        self.assertNotEqual(other_model.key_for(request()), base)
        self.assertNotEqual(other_model.slug, cached.slug)
        self.assertTrue(cached.slug.startswith('m1-'))

    def test_slug_is_filesystem_safe(self):
        _, cached = self.make(model='Qwen/Qwen2.5-7B Instruct:latest')
        self.assertNotIn('/', cached.slug)
        self.assertRegex(cached.slug, r'^Qwen-Qwen2\.5-7B-Instruct-latest-[0-9a-f]{8}$')
        cached.complete(request())
        self.assertTrue((self.tmp / cached.slug).is_dir())

    def test_errors_never_cached(self):
        state = {'n': 0}

        def flaky(req):
            state['n'] += 1
            if state['n'] == 1:
                raise ProviderError('outage', retryable=True, kind='timeout')
            return 'recovered'
        inner, cached = self.make({'*': flaky})
        with self.assertRaises(ProviderError):
            cached.complete(request())
        self.assertFalse(cached.shard_path.exists())
        self.assertEqual(cached.complete(request()).text, 'recovered')
        self.assertTrue(cached.complete(request()).cached)
        self.assertEqual((inner.counts, len(lines(cached.shard_path))), ({'curator': 2}, 1))

    def test_shards_share_one_index(self):
        inner_a, a = self.make({'*': 'from A'}, shard='a')
        a.complete(request('q1'))
        inner_b, b = self.make({'*': 'from B'}, shard='b')
        hit = b.complete(request('q1'))
        self.assertEqual((hit.text, hit.cached, inner_b.counts), ('from A', True, {}))
        b.complete(request('q2'))
        self.assertEqual(sorted(p.name for p in (self.tmp / a.slug).glob('*.jsonl')), ['a.jsonl', 'b.jsonl'])
        inner_c, c = self.make({'*': 'from C'}, shard='c')
        self.assertEqual([c.complete(request(q)).text for q in ('q1', 'q2')], ['from A', 'from B'])
        self.assertEqual(inner_c.counts, {})

    def test_replay_only(self):
        _, cached = self.make({'*': 'stored'})
        cached.complete(request('known'))
        replay = CachedProvider(None, self.tmp)
        hit = replay.complete(request('known'))
        self.assertEqual((hit.text, hit.cached, hit.model), ('stored', True, 'm1'))
        with self.assertRaises(ProviderError) as caught:
            replay.complete(request('unknown'))
        self.assertEqual((caught.exception.kind, caught.exception.retryable), ('cache_miss', False))
        self.assertEqual(replay.describe(), {'kind': 'replay', 'cache': True})
        self.assertTrue(replay.health())
        self.assertEqual(replay.name, 'replay')
        self.assertEqual(CachedProvider(None, self.tmp / cached.slug).complete(request('known')).text, 'stored')

    def test_disabled_bypasses_cache(self):
        inner, cached = self.make(enabled=False)
        for _ in range(2):
            self.assertFalse(cached.complete(request()).cached)
        self.assertEqual(inner.counts, {'curator': 2})
        self.assertEqual(list(self.tmp.rglob('*.jsonl')), [])
        with self.assertRaises(ProviderError):
            CachedProvider(None, self.tmp, enabled=False).complete(request())

    def test_describe_health_and_name(self):
        inner, cached = self.make(name='cached-m1')
        self.assertEqual(cached.describe(), dict(inner.describe(), cache=True))
        self.assertNotIn('cache', inner.describe())
        self.assertTrue(cached.health())
        self.assertEqual(cached.name, 'cached-m1')

    def test_malformed_lines_are_skipped(self):
        _, cached = self.make({'*': 'good'})
        cached.complete(request('ok'))
        with open(cached.shard_path, 'a', encoding='utf-8') as fh:
            fh.write('{"key": "partial", "fingerprint": "ab')
        inner2, again = self.make({'*': 'fresh'})
        self.assertTrue(again.complete(request('ok')).cached)
        self.assertEqual(again.complete(request('new')).text, 'fresh')
        self.assertEqual(inner2.counts, {'curator': 1})

    def test_concurrent_writes_stay_valid(self):
        inner, cached = self.make()
        errors = []

        def worker(i):
            try:
                for j in range(10):
                    cached.complete(request(f'q{i}-{j}'))
            except Exception as exc:                # noqa: BLE001 - collected for the assertion
                errors.append(exc)
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(lines(cached.shard_path)), 60)
        self.assertEqual(len(inner.calls), 60)


if __name__ == '__main__':
    unittest.main()
