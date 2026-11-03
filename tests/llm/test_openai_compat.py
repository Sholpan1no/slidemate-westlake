"""Chat Completions body shape, response parsing, error mapping, retry, and health polling."""
import unittest
from urllib import error

from slidemate.llm.base import GenerationParams, Message, ProviderError, Request, Usage
from slidemate.llm.openai_compat import OpenAICompatProvider
from slidemate.llm.retry import RetryPolicy

from .fakes import SECRET_KEY, Clock, FakeOpener, FakeResponse, chat_reply, http_error, image, request

NO_RETRY = RetryPolicy(max_attempts=1)
NO_JITTER = RetryPolicy(max_attempts=3, jitter=False)


def provider(opener, sleeps=None, **kw):
    kw.setdefault('retry', NO_RETRY)
    kw.setdefault('sleep', sleeps.append if sleeps is not None else (lambda s: None))
    return OpenAICompatProvider('https://gw.example/v1/', 'qwen-7b', SECRET_KEY, opener=opener, **kw)


class BodyTests(unittest.TestCase):
    def test_text_messages_use_string_content(self):
        opener = FakeOpener(chat_reply('hi'))
        params = GenerationParams(temperature=0.2, top_p=0.9, seed=7, max_tokens=123, stop=('END',))
        req = Request('SYS', (Message('user', 'Q1'), Message('assistant', 'A1'), Message('user', 'Q2')), params, 'curator')
        response = provider(opener).complete(req)
        body = opener.body()
        self.assertEqual(body['messages'], [{'role': 'system', 'content': 'SYS'}, {'role': 'user', 'content': 'Q1'},
                                            {'role': 'assistant', 'content': 'A1'}, {'role': 'user', 'content': 'Q2'}])
        self.assertEqual(body['model'], 'qwen-7b')
        self.assertEqual((body['temperature'], body['top_p'], body['seed']), (0.2, 0.9, 7))
        self.assertEqual((body['stop'], body['max_tokens'], body['stream']), (['END'], 123, False))
        self.assertNotIn('response_format', body)
        req_sent, timeout = opener.requests[0]
        self.assertEqual(req_sent.full_url, 'https://gw.example/v1/chat/completions')
        self.assertEqual(req_sent.get_method(), 'POST')
        self.assertEqual(timeout, 120.0)
        self.assertEqual(opener.header('Authorization'), 'Bearer ' + SECRET_KEY)
        self.assertEqual(opener.header('Content-type'), 'application/json')
        self.assertEqual(opener.header('Accept'), 'application/json')
        self.assertEqual((response.text, response.model, response.attempts, response.cached), ('hi', 'qwen-7b', 1, False))

    def test_optional_params_omitted_when_unset(self):
        opener = FakeOpener(chat_reply())
        provider(opener).complete(request())
        body = opener.body()
        for key in ('temperature', 'top_p', 'seed', 'stop', 'response_format'):
            self.assertNotIn(key, body)
        self.assertEqual(body['max_tokens'], 3000)

    def test_empty_system_omits_system_message(self):
        opener = FakeOpener(chat_reply())
        provider(opener).complete(request(system=''))
        self.assertEqual([m['role'] for m in opener.body()['messages']], ['user'])

    def test_images_become_parts(self):
        img = image()
        opener = FakeOpener(chat_reply())
        provider(opener).complete(request('Look', images=(img,)))
        content = opener.body()['messages'][1]['content']
        self.assertEqual(content, [{'type': 'text', 'text': 'Look'},
                                   {'type': 'image_url', 'image_url': {'url': img.data_url(), 'detail': 'auto'}}])
        self.assertTrue(content[1]['image_url']['url'].startswith('data:image/png;base64,'))

    def test_json_mode_sets_response_format(self):
        opener = FakeOpener(chat_reply('{}'))
        provider(opener).complete(request(json_mode=True))
        self.assertEqual(opener.body()['response_format'], {'type': 'json_object'})

    def test_json_mode_ignored_when_unsupported(self):
        opener = FakeOpener(chat_reply('{}'))
        provider(opener, supports_json_mode=False).complete(request(json_mode=True))
        self.assertNotIn('response_format', opener.body())

    def test_extra_body_merged_last(self):
        opener = FakeOpener(chat_reply())
        provider(opener, extra_body={'top_k': 20, 'max_tokens': 5}).complete(request(max_tokens=99))
        body = opener.body()
        self.assertEqual((body['top_k'], body['max_tokens']), (20, 5))

    def test_no_authorization_header_without_key(self):
        opener = FakeOpener(chat_reply())
        OpenAICompatProvider('http://localhost:8000/v1', 'local', opener=opener, retry=NO_RETRY).complete(request())
        self.assertIsNone(opener.header('Authorization'))
        self.assertEqual(opener.requests[0][0].full_url, 'http://localhost:8000/v1/chat/completions')

    def test_text_only_refuses_images_before_network(self):
        opener = FakeOpener(AssertionError('network must not be touched'))
        with self.assertRaises(ProviderError) as caught:
            provider(opener, text_only=True).complete(request(images=(image(),)))
        self.assertEqual((caught.exception.kind, caught.exception.retryable, opener.calls), ('images_unsupported', False, 0))
        provider(FakeOpener(chat_reply()), text_only=True).complete(request())


class ResponseTests(unittest.TestCase):
    def test_length_finish_reason_is_truncated(self):
        opener = FakeOpener(chat_reply('partial', finish='length'))
        with self.assertRaises(ProviderError) as caught:
            provider(opener, retry=NO_JITTER).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.retryable, opener.calls), ('truncated', False, 1))

    def test_empty_text_is_retryable_empty(self):
        opener = FakeOpener(chat_reply('   '))
        with self.assertRaises(ProviderError) as caught:
            provider(opener, retry=RetryPolicy(max_attempts=2, jitter=False)).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.retryable), ('empty', True))
        self.assertEqual((opener.calls, caught.exception.attempts), (2, 2))

    def test_content_parts_joined(self):
        parts = [{'type': 'text', 'text': 'alpha '}, {'type': 'image_url', 'image_url': {'url': 'x'}}, {'type': 'text', 'text': 'beta'}]
        response = provider(FakeOpener(chat_reply(content=parts))).complete(request())
        self.assertEqual(response.text, 'alpha beta')

    def test_usage_and_model_from_response(self):
        usage = {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}
        response = provider(FakeOpener(chat_reply('ok', usage=usage, model='qwen-7b-instruct-v2'))).complete(request())
        self.assertEqual(response.usage, Usage(10, 5, 15))
        self.assertEqual(response.model, 'qwen-7b-instruct-v2')
        self.assertEqual(response.finish_reason, 'stop')
        self.assertEqual(response.raw['choices'][0]['message']['content'], 'ok')
        self.assertGreaterEqual(response.latency_ms, 0)

    def test_missing_usage_keys_are_none(self):
        response = provider(FakeOpener(chat_reply('ok', usage={'prompt_tokens': 3}))).complete(request())
        self.assertEqual(response.usage, Usage(3, None, None))
        self.assertEqual(provider(FakeOpener(chat_reply('ok'))).complete(request()).usage, Usage())

    def test_malformed_payload_is_provider_error(self):
        for payload in ({}, {'choices': []}, {'choices': [{'message': None}]}):
            with self.assertRaises(ProviderError) as caught:
                provider(FakeOpener(payload)).complete(request())
            self.assertEqual(caught.exception.kind, 'provider')


class ErrorTests(unittest.TestCase):
    def test_429_then_success_honours_retry_after(self):
        sleeps = []
        opener = FakeOpener(http_error(429, Retry_After=3), chat_reply('ok'))
        response = provider(opener, sleeps, retry=NO_JITTER).complete(request())
        self.assertEqual((response.text, response.attempts, opener.calls, sleeps), ('ok', 2, 2, [3.0]))

    def test_429_without_numeric_retry_after_uses_backoff(self):
        sleeps = []
        opener = FakeOpener(http_error(429, Retry_After='Wed, 21 Oct 2026 07:28:00 GMT'), chat_reply('ok'))
        provider(opener, sleeps, retry=NO_JITTER).complete(request())
        self.assertEqual(sleeps, [1.0])

    def test_429_exhausted_is_rate_limit(self):
        opener = FakeOpener(http_error(429))
        with self.assertRaises(ProviderError) as caught:
            provider(opener, retry=RetryPolicy(max_attempts=2, jitter=False)).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.status, caught.exception.retryable, opener.calls),
                         ('rate_limit', 429, True, 2))

    def test_401_and_403_are_auth_and_not_retried(self):
        for status in (401, 403):
            sleeps = []
            opener = FakeOpener(http_error(status), chat_reply('ok'))
            with self.assertRaises(ProviderError) as caught:
                provider(opener, sleeps, retry=NO_JITTER).complete(request())
            exc = caught.exception
            self.assertEqual((exc.kind, exc.status, exc.retryable, opener.calls, sleeps), ('auth', status, False, 1, []))
            self.assertNotIn('SENSITIVE', str(exc))
            self.assertNotIn(SECRET_KEY, str(exc))

    def test_other_4xx_not_retryable(self):
        for status in (400, 404, 422):
            opener = FakeOpener(http_error(status), chat_reply('ok'))
            with self.assertRaises(ProviderError) as caught:
                provider(opener, retry=NO_JITTER).complete(request())
            self.assertEqual((caught.exception.kind, caught.exception.retryable, opener.calls), ('provider', False, 1))

    def test_retryable_statuses_retry_then_succeed(self):
        for status in (408, 409, 425, 500, 502, 503, 504, 599):
            sleeps = []
            opener = FakeOpener(http_error(status), chat_reply('ok'))
            response = provider(opener, sleeps, retry=NO_JITTER).complete(request())
            self.assertEqual((response.attempts, opener.calls, sleeps), (2, 2, [1.0]), status)

    def test_5xx_exhausted_is_retryable_provider(self):
        with self.assertRaises(ProviderError) as caught:
            provider(FakeOpener(http_error(503))).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.status, caught.exception.retryable), ('provider', 503, True))

    def test_transport_failures_are_timeouts(self):
        for exc in (error.URLError('SENSITIVE reason'), TimeoutError('SENSITIVE'), ConnectionResetError('SENSITIVE')):
            opener = FakeOpener(exc, chat_reply('ok'))
            with self.assertRaises(ProviderError) as caught:
                provider(opener).complete(request())
            self.assertEqual((caught.exception.kind, caught.exception.retryable), ('timeout', True))
            self.assertNotIn('SENSITIVE', str(caught.exception))
            sleeps = []
            response = provider(FakeOpener(exc, chat_reply('ok')), sleeps, retry=NO_JITTER).complete(request())
            self.assertEqual((response.attempts, sleeps), (2, [1.0]))

    def test_invalid_json_is_retryable_provider_error(self):
        with self.assertRaises(ProviderError) as caught:
            provider(FakeOpener(FakeResponse(b'<html>SENSITIVE</html>'))).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.retryable), ('provider', True))
        self.assertNotIn('SENSITIVE', str(caught.exception))

    def test_oversized_body_rejected(self):
        with self.assertRaises(ProviderError) as caught:
            provider(FakeOpener(chat_reply('x' * 200)), max_response_bytes=64).complete(request())
        self.assertEqual(caught.exception.kind, 'provider')
        provider(FakeOpener(chat_reply('x' * 200)), max_response_bytes=1024).complete(request())

    def test_messages_never_relay_body(self):
        for status in (400, 401, 403, 404, 429, 500, 502):
            with self.assertRaises(ProviderError) as caught:
                provider(FakeOpener(http_error(status, body=b'SENSITIVE ' + SECRET_KEY.encode()))).complete(request())
            self.assertNotIn('SENSITIVE', caught.exception.message)
            self.assertNotIn(SECRET_KEY, caught.exception.message)


class HealthTests(unittest.TestCase):
    def test_single_probe_ok(self):
        opener = FakeOpener({'data': []})
        self.assertTrue(provider(opener).health())
        req, timeout = opener.requests[0]
        self.assertEqual((req.full_url, req.get_method(), timeout), ('https://gw.example/v1/models', 'GET', 120.0))
        self.assertEqual(opener.header('Authorization'), 'Bearer ' + SECRET_KEY)
        self.assertIsNone(req.data)

    def test_single_probe_failure_does_not_sleep(self):
        for outcome in (http_error(503), error.URLError('down'), FakeResponse({'data': []}, status=302)):
            clock = Clock()
            self.assertFalse(provider(FakeOpener(outcome), clock=clock, sleep=clock.sleep).health())
            self.assertEqual(clock.sleeps, [])

    def test_poll_backs_off_until_success(self):
        clock = Clock()
        opener = FakeOpener(error.URLError('down'), http_error(503), error.URLError('down'), {'data': []})
        self.assertTrue(provider(opener, clock=clock, sleep=clock.sleep).health(timeout_s=120.0))
        self.assertEqual((clock.sleeps, opener.calls), ([1.0, 2.0, 4.0], 4))

    def test_poll_gives_up_at_deadline(self):
        clock = Clock()
        opener = FakeOpener(error.URLError('down'))
        self.assertFalse(provider(opener, clock=clock, sleep=clock.sleep).health(timeout_s=100.0))
        self.assertEqual(clock.sleeps, [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0, 9.0])
        self.assertEqual(sum(clock.sleeps), 100.0)
        self.assertEqual(opener.calls, len(clock.sleeps) + 1)
        self.assertLessEqual(max(clock.sleeps), 30.0)


class DescribeTests(unittest.TestCase):
    def test_describe_has_no_key(self):
        p = provider(FakeOpener(chat_reply()), extra_body={'top_k': 1}, text_only=True, supports_json_mode=False)
        described = p.describe()
        self.assertEqual(described, {'kind': 'openai_compat', 'name': 'openai-compat', 'base_url': 'https://gw.example/v1',
                                     'model': 'qwen-7b', 'timeout_s': 120.0, 'supports_json_mode': False,
                                     'text_only': True, 'extra_body': {'top_k': 1}})
        self.assertNotIn(SECRET_KEY, repr(described))
        self.assertNotIn(SECRET_KEY, repr(vars(p).keys()))

    def test_defaults(self):
        p = OpenAICompatProvider('http://h/v1', 'm')
        self.assertEqual((p.retry, p.name, p.timeout_s), (RetryPolicy(), 'openai-compat', 120.0))
        self.assertIsNone(p.describe()['extra_body'])


if __name__ == '__main__':
    unittest.main()
