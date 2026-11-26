"""Private transport-attempt ledger for formal Chat Completions generation.

An upstream response is durably recorded before the normal provider parser can reject
truncation or an invalid response contract. Final message content is retained verbatim
(apart from credential-echo redaction); reasoning is represented only by hash and size.
"""
from __future__ import annotations

import base64
import contextvars
import datetime
import hashlib
import json
import os
from pathlib import Path
import threading
import uuid
from dataclasses import replace

from ._http import auth_headers, json_request, request_json
from .openai_compat import OpenAICompatProvider


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False).encode('utf-8')


class AuditedOpenAICompatProvider(OpenAICompatProvider):
    """Use normal transport/retries, retaining one received/error event per attempt.

    ``context`` is an optional callable returning run-item metadata (for example lecture,
    section and source revision). ``upstream_response`` events are fsynced before parsing;
    a subsequent ``parse_error`` event names any provider-contract failure on that attempt.
    Neither authorization headers, base64 image payloads nor raw reasoning are persisted.
    """

    def __init__(self, base_url, model, api_key='', *, ledger_path, run_id, context=None, **kwargs):
        super().__init__(base_url, model, api_key, **kwargs)
        self.ledger_path = Path(ledger_path)
        self.run_id, self.context = run_id, context
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._ledger_lock = threading.Lock()
        self._logical_call = contextvars.ContextVar('audited_provider_call_' + uuid.uuid4().hex, default=None)

    def build_body(self, request):
        body = super().build_body(request)
        if body.get('seed') is None:
            body.pop('seed', None)
        return body

    def complete(self, request):
        metadata = self.context() if self.context is not None else None
        images = []
        for message_index, message in enumerate(request.messages):
            for image_index, image in enumerate(message.images):
                images.append({'message_index': message_index, 'image_index': image_index,
                               'sha256': image.sha256, 'mime': image.mime, 'path': image.path,
                               'width': image.width, 'height': image.height})
        state = {'logical_call_id': uuid.uuid4().hex, 'attempt': 0, 'tag': request.tag,
                 'context': metadata, 'request_sha256': request.fingerprint(),
                 'prompt_sha256': request.prompt_sha(), 'source_images': images}
        token = self._logical_call.set(state)
        try:
            response = super().complete(request)
            return replace(response, text=self._redact(response.text), raw=None)
        finally:
            self._logical_call.reset(token)

    def _redact(self, text):
        return text.replace(self._api_key, '[redacted]') if self._api_key else text

    @staticmethod
    def _request_view(body):
        """Retain sent text and image hashes, without duplicating image bytes."""
        messages = []
        for message in body.get('messages', []):
            content = message.get('content')
            if isinstance(content, list):
                parts = []
                for part in content:
                    if part.get('type') == 'image_url':
                        image = part['image_url']
                        url = image.get('url', '')
                        header, separator, encoded = url.partition(',')
                        if not separator or not header.startswith('data:') or not header.endswith(';base64'):
                            raise ValueError('Audited image input must use an inline base64 data URL')
                        raw = base64.b64decode(encoded, validate=True)
                        parts.append({'type': 'image_url', 'image': {'sha256': _sha(raw),
                                      'bytes': len(raw), 'mime': header[5:-7],
                                      'detail': image.get('detail')}})
                    else:
                        parts.append(dict(part))
                content = parts
            messages.append({'role': message.get('role'), 'content': content})
        return {'model': body.get('model'), 'parameters': {k: v for k, v in body.items()
                if k not in ('messages', 'model')}, 'messages': messages}

    def _response_view(self, data):
        """Record final content as received, not the stripped parsed answer."""
        choices = []
        raw_choices = data.get('choices', []) if isinstance(data, dict) else []
        for choice in raw_choices if isinstance(raw_choices, list) else []:
            if not isinstance(choice, dict):
                choices.append({'invalid_choice_type': type(choice).__name__})
                continue
            message = choice.get('message') or {}
            if not isinstance(message, dict):
                choices.append({'index': choice.get('index'), 'finish_reason': choice.get('finish_reason'),
                                'invalid_message_type': type(message).__name__})
                continue
            content = message.get('content')
            reasoning = message.get('reasoning_content')
            if reasoning is None:
                reasoning = ''
            reasoning_bytes = reasoning.encode('utf-8') if isinstance(reasoning, str) else _json_bytes(reasoning)
            choices.append({'index': choice.get('index'), 'finish_reason': choice.get('finish_reason'),
                            'message': {'role': message.get('role'), 'content': content,
                                        'content_sha256': _sha(content.encode('utf-8') if isinstance(content, str)
                                                               else _json_bytes(content)),
                                        'reasoning_sha256': _sha(reasoning_bytes),
                                        'reasoning_chars': len(reasoning) if isinstance(reasoning, str) else None,
                                        'credential_echo_redacted': bool(self._api_key and
                                            self._api_key in (content if isinstance(content, str) else json.dumps(content)))}})
        return {'model': data.get('model') if isinstance(data, dict) else None,
                'usage': data.get('usage') if isinstance(data, dict) else None, 'choices': choices}

    def _once(self, body):
        state = self._logical_call.get()
        if state is None:
            raise RuntimeError('Audited transport must be invoked through complete()')
        state['attempt'] += 1
        attempt = state['attempt']
        base = {k: v for k, v in state.items() if k != 'attempt'}
        base.update(run_id=self.run_id, attempt_index=attempt,
                    requested_model=body.get('model'), request_body_sha256=_sha(_json_bytes(body)),
                    request=self._request_view(body))
        start = self._clock()
        req = json_request(self.base_url + '/chat/completions', body, auth_headers(self._api_key))
        try:
            data = request_json(self._opener, req, timeout_s=self.timeout_s,
                                max_bytes=self.max_response_bytes, retry_status=self.retry.retry_status)
        except Exception as exc:
            self._append({**base, 'event': 'transport_error',
                          'latency_ms': int((self._clock() - start) * 1000),
                          'error_kind': getattr(exc, 'kind', type(exc).__name__),
                          'http_status': getattr(exc, 'status', None),
                          'retryable': getattr(exc, 'retryable', False)})
            raise
        latency_ms = int((self._clock() - start) * 1000)
        entry = {**base, 'event': 'upstream_response', 'latency_ms': latency_ms,
                 'returned_model': data.get('model') if isinstance(data, dict) else None,
                 'parsed_response_sha256': _sha(_json_bytes(data)),
                 'upstream_response': self._response_view(data)}
        # This append completes (including fsync) before _parse can reject partial text.
        self._append(entry)
        try:
            return self._parse(data, latency_ms)
        except Exception as exc:
            self._append({**base, 'event': 'parse_error', 'latency_ms': latency_ms,
                          'error_kind': getattr(exc, 'kind', type(exc).__name__),
                          'http_status': getattr(exc, 'status', None),
                          'retryable': getattr(exc, 'retryable', False)})
            raise

    def _append(self, entry):
        entry['ts'] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')
        line = self._redact(json.dumps(entry, ensure_ascii=False)) + '\n'
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0)
        with self._ledger_lock:
            descriptor = os.open(self.ledger_path, flags, 0o600)
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, 'a', encoding='utf-8') as stream:
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())

    def describe(self):
        return {**super().describe(), 'audit': {'transport_attempts': True,
                'raw_final_content_before_parse': True, 'reasoning_storage': 'hash_and_size_only'}}
