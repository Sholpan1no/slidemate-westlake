"""Responses API body shape, output extraction, and error mapping."""
import unittest

import slidemate.llm as llm
from slidemate.llm.base import GenerationParams, Message, ProviderError, Request, Usage
from slidemate.llm.responses import ResponsesProvider, extract_output_text
from slidemate.llm.retry import RetryPolicy

from .fakes import SECRET_KEY, FakeOpener, http_error, image, request


def provider(opener, sleeps=None, **kw):
    kw.setdefault('sleep', sleeps.append if sleeps is not None else (lambda s: None))
    return ResponsesProvider('https://api.example/v1/', 'gpt-x', SECRET_KEY, opener=opener, **kw)


def reply(text='OK', status='completed', usage=None, model=None):
    data = {'status': status, 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}]}
    if usage is not None:
        data['usage'] = usage
    if model:
        data['model'] = model
    return data


class BodyTests(unittest.TestCase):
    def test_body_shape_with_image_and_json_mode(self):
        img = image()
        opener = FakeOpener(reply('{"a": 1}'))
        params = GenerationParams(temperature=0.1, top_p=0.5, max_tokens=200, json_mode=True, seed=3)
        response = provider(opener).complete(Request('SYS', (Message('user', 'Look', (img,)),), params, 'tutor'))
        body = opener.body()
        self.assertEqual(body['model'], 'gpt-x')
        self.assertEqual(body['instructions'], 'SYS')
        self.assertEqual(body['input'], [{'role': 'user', 'content': [
            {'type': 'input_text', 'text': 'Look'},
            {'type': 'input_image', 'image_url': img.data_url(), 'detail': 'auto'}]}])
        self.assertEqual((body['max_output_tokens'], body['store'], body['stream']), (200, False, False))
        self.assertEqual((body['temperature'], body['top_p']), (0.1, 0.5))
        self.assertEqual(body['text'], {'format': {'type': 'json_object'}})
        self.assertNotIn('seed', body)
        req, timeout = opener.requests[0]
        self.assertEqual((req.full_url, req.get_method(), timeout), ('https://api.example/v1/responses', 'POST', 90.0))
        self.assertEqual(opener.header('Authorization'), 'Bearer ' + SECRET_KEY)
        self.assertEqual(response.text, '{"a": 1}')

    def test_optional_fields_omitted(self):
        opener = FakeOpener(reply())
        provider(opener).complete(request())
        body = opener.body()
        for key in ('temperature', 'top_p', 'text'):
            self.assertNotIn(key, body)
        self.assertEqual(body['input'][0]['content'], [{'type': 'input_text', 'text': 'Hello'}])


class ParseTests(unittest.TestCase):
    def test_extract_output_text(self):
        self.assertEqual(extract_output_text({'output_text': '  direct  '}), 'direct')
        data = {'output': [{'type': 'reasoning', 'content': [{'type': 'output_text', 'text': 'skip'}]},
                           {'type': 'message', 'content': [{'type': 'output_text', 'text': 'one'},
                                                           {'type': 'refusal', 'refusal': 'no'},
                                                           {'type': 'other', 'text': 'ignored'}]}]}
        self.assertEqual(extract_output_text(data), 'one\nno')
        self.assertEqual(extract_output_text({}), '')
        self.assertIs(llm.extract_output_text, extract_output_text)

    def test_incomplete_or_failed_status_is_truncated(self):
        for status in ('incomplete', 'failed'):
            with self.assertRaises(ProviderError) as caught:
                provider(FakeOpener(reply('partial', status=status))).complete(request())
            self.assertEqual((caught.exception.kind, caught.exception.retryable), ('truncated', False))

    def test_empty_output_is_empty_kind(self):
        with self.assertRaises(ProviderError) as caught:
            provider(FakeOpener(reply('   '))).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.retryable), ('empty', True))

    def test_usage_model_and_finish_reason(self):
        usage = {'input_tokens': 7, 'output_tokens': 2, 'total_tokens': 9}
        response = provider(FakeOpener(reply('ok', usage=usage, model='gpt-x-2026'))).complete(request())
        self.assertEqual(response.usage, Usage(7, 2, 9))
        self.assertEqual((response.model, response.finish_reason, response.attempts, response.cached), ('gpt-x-2026', 'completed', 1, False))
        self.assertEqual(provider(FakeOpener(reply('ok'))).complete(request()).model, 'gpt-x')

    def test_default_policy_is_single_attempt(self):
        opener = FakeOpener(http_error(500), reply('ok'))
        with self.assertRaises(ProviderError) as caught:
            provider(opener).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.retryable, opener.calls), ('provider', True, 1))

    def test_explicit_retry_policy_applies(self):
        sleeps = []
        opener = FakeOpener(http_error(500), reply('ok'))
        response = provider(opener, sleeps, retry=RetryPolicy(max_attempts=2, jitter=False)).complete(request())
        self.assertEqual((response.attempts, opener.calls, sleeps), (2, 2, [1.0]))

    def test_auth_error_not_relayed(self):
        with self.assertRaises(ProviderError) as caught:
            provider(FakeOpener(http_error(401))).complete(request())
        self.assertEqual((caught.exception.kind, caught.exception.retryable), ('auth', False))
        self.assertNotIn('SENSITIVE', str(caught.exception))
        self.assertNotIn(SECRET_KEY, str(caught.exception))


class MiscTests(unittest.TestCase):
    def test_health_and_describe(self):
        p = provider(FakeOpener(reply()))
        self.assertTrue(p.health())
        self.assertTrue(p.health(timeout_s=5.0))
        self.assertEqual(p.describe(), {'kind': 'responses', 'name': 'openai-responses', 'api_base': 'https://api.example/v1',
                                        'model': 'gpt-x', 'timeout_s': 90.0})
        self.assertNotIn(SECRET_KEY, repr(p.describe()))
        self.assertEqual(p.retry, RetryPolicy(max_attempts=1))


if __name__ == '__main__':
    unittest.main()
