"""Durable raw-final-content capture before parsing, using a synthetic local HTTP server."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from slidemate.core.types import ImageRef
from slidemate.llm.audited import AuditedOpenAICompatProvider
from slidemate.llm.base import GenerationParams, Message, ProviderError, Request
from slidemate.llm.retry import RetryPolicy


KEY = 'SYNTHETIC_AUDITED_KEY'
MODEL = 'DeepSeek-V4.1-Flash'


class AuditedProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = Path(self.temp.name) / 'private' / 'transport.jsonl'
        self.received, self.responses = [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass

            def do_POST(self):
                self.server.test.assertEqual(self.path, '/v1/chat/completions')
                self.server.test.assertEqual(self.headers.get('Authorization'), 'Bearer ' + KEY)
                outer.received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                status, data = outer.responses.pop(0)
                body = json.dumps(data).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers(); self.wfile.write(body)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.test = self
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reply(self, text='{"tasks": []}', *, finish='stop', reasoning='PRIVATE_REASONING'):
        return {'model': MODEL, 'choices': [{'index': 0, 'finish_reason': finish,
                'message': {'role': 'assistant', 'content': text, 'reasoning_content': reasoning}}],
                'usage': {'prompt_tokens': 12, 'completion_tokens': 7, 'total_tokens': 19,
                          'completion_tokens_details': {'reasoning_tokens': 4}}}

    def provider(self, **kwargs):
        kwargs.setdefault('retry', RetryPolicy(max_attempts=1))
        return AuditedOpenAICompatProvider(f'http://127.0.0.1:{self.server.server_port}/v1', MODEL, KEY,
                   ledger_path=self.ledger, run_id='round1', context=lambda: {'lecture': 'source-1', 'revision': 'sha'},
                   supports_json_mode=False, **kwargs)

    def request(self, images=()):
        return Request('Curator system.', (Message('user', 'Source text; physical pages 2, 3 and 4.', images),),
                       params=GenerationParams(temperature=0.7, seed=None, max_tokens=2345), tag='curator')

    def entries(self):
        return [json.loads(line) for line in self.ledger.read_text().splitlines()]

    def test_truncated_final_text_is_fsynced_before_parser_rejects_it(self):
        text = '  {"tasks":[{"question":"partial'  # Exact partial response must survive.
        self.responses.append((200, self.reply(text, finish='length')))
        provider = self.provider()
        parse = provider._parse

        def parse_after_disk_write(data, latency):
            entry = self.entries()[0]
            self.assertEqual(entry['event'], 'upstream_response')
            self.assertEqual(entry['upstream_response']['choices'][0]['message']['content'], text)
            return parse(data, latency)

        provider._parse = parse_after_disk_write
        with self.assertRaises(ProviderError) as error:
            provider.complete(self.request())
        self.assertEqual(error.exception.kind, 'truncated')
        response, failure = self.entries()
        self.assertEqual(failure['event'], 'parse_error')
        self.assertEqual(failure['error_kind'], 'truncated')
        self.assertEqual(response['logical_call_id'], failure['logical_call_id'])
        self.assertEqual(response['attempt_index'], 1)
        self.assertEqual(response['requested_model'], MODEL)
        self.assertEqual(response['returned_model'], MODEL)
        self.assertEqual(response['upstream_response']['usage']['total_tokens'], 19)
        self.assertEqual(self.ledger.stat().st_mode & 0o777, 0o600)
        self.assertNotIn('PRIVATE_REASONING', self.ledger.read_text())
        self.assertEqual(response['upstream_response']['choices'][0]['message']['reasoning_sha256'],
                         hashlib.sha256(b'PRIVATE_REASONING').hexdigest())

    def test_three_image_payloads_reach_http_and_ledger_has_hashes_not_base64(self):
        from PIL import Image
        images = []
        for index, color in enumerate(('red', 'green', 'blue'), 2):
            stream = io.BytesIO(); Image.new('RGB', (32, 24), color).save(stream, format='PNG')
            path = Path(self.temp.name) / f'page-{index}.png'; path.write_bytes(stream.getvalue())
            images.append(ImageRef.from_bytes(stream.getvalue(), 'image/png', width=32, height=24, path=str(path)))
        self.responses.append((200, self.reply('  original answer\n')))
        response = self.provider(text_only=False).complete(self.request(tuple(images)))
        self.assertEqual(response.text, 'original answer')
        self.assertIsNone(response.raw)
        sent = self.received[0]
        self.assertEqual(sent['model'], MODEL)
        self.assertEqual(sent['temperature'], 0.7)
        self.assertNotIn('seed', sent)
        self.assertNotIn('response_format', sent)
        parts = sent['messages'][1]['content']
        self.assertEqual([p['type'] for p in parts], ['text'] + ['image_url'] * 3)
        entry = self.entries()[0]
        for image, part, saved, source in zip(images, parts[1:], entry['request']['messages'][1]['content'][1:], entry['source_images']):
            payload = base64.b64decode(part['image_url']['url'].split(',', 1)[1], validate=True)
            self.assertEqual(hashlib.sha256(payload).hexdigest(), image.sha256)
            self.assertEqual(saved['image']['sha256'], image.sha256)
            self.assertEqual(source['path'], image.path)
            self.assertNotIn(part['image_url']['url'], self.ledger.read_text())
        self.assertEqual(entry['request']['parameters']['temperature'], 0.7)
        self.assertNotIn('seed', entry['request']['parameters'])
        self.assertEqual(entry['upstream_response']['choices'][0]['message']['content'], '  original answer\n')
        self.assertNotIn(KEY, self.ledger.read_text())
        self.assertNotIn('Authorization', self.ledger.read_text())

    def test_transport_retries_are_separate_attempts_and_errors_never_relay_body(self):
        self.responses.extend([(503, {'error': 'PRIVATE_HTTP_BODY ' + KEY}), (200, self.reply('answer')),
                               (200, self.reply('next answer'))])
        provider = self.provider(retry=RetryPolicy(max_attempts=2, jitter=False), sleep=lambda _: None)
        self.assertEqual(provider.complete(self.request()).attempts, 2)
        provider.complete(self.request())
        failed, ok, next_call = self.entries()
        self.assertEqual([e['event'] for e in (failed, ok, next_call)],
                         ['transport_error', 'upstream_response', 'upstream_response'])
        self.assertEqual([e['attempt_index'] for e in (failed, ok, next_call)], [1, 2, 1])
        self.assertEqual(failed['http_status'], 503)
        self.assertTrue(failed['retryable'])
        self.assertEqual(failed['logical_call_id'], ok['logical_call_id'])
        self.assertNotEqual(ok['logical_call_id'], next_call['logical_call_id'])
        self.assertNotIn('PRIVATE_HTTP_BODY', self.ledger.read_text())
        self.assertNotIn(KEY, self.ledger.read_text())

    def test_key_echo_is_redacted_while_original_content_hash_is_retained(self):
        raw = 'Echo: ' + KEY
        self.responses.append((200, self.reply(raw)))
        response = self.provider().complete(self.request())
        self.assertEqual(response.text, 'Echo: [redacted]')
        message = self.entries()[0]['upstream_response']['choices'][0]['message']
        self.assertEqual(message['content'], 'Echo: [redacted]')
        self.assertEqual(message['content_sha256'], hashlib.sha256(raw.encode()).hexdigest())
        self.assertTrue(message['credential_echo_redacted'])
        self.assertNotIn(KEY, self.ledger.read_text())


if __name__ == '__main__': unittest.main()
