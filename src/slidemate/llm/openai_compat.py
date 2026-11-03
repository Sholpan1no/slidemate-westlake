"""Chat Completions transport for any OpenAI-compatible endpoint (cloud gateway or local vLLM)."""
from __future__ import annotations

import http.client
import time
from dataclasses import replace
from urllib import request as urlrequest

from ._http import auth_headers, json_request, request_json, status_ok
from .base import ProviderError, Response, Usage
from .retry import RetryPolicy, run_with_retry

HEALTH_MAX_BACKOFF_S = 30.0


def _message_content(message):
    """Plain string without images (campus gateways require this); parts list with images."""
    if not message.images:
        return message.text
    parts = [{'type': 'text', 'text': message.text}]
    for image in message.images:
        parts.append({'type': 'image_url', 'image_url': {'url': image.data_url(), 'detail': 'auto'}})
    return parts


def _content_text(content):
    """`message.content` is a string or a list of parts; join the text parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ''.join(p.get('text', '') for p in content if isinstance(p, dict) and p.get('type') == 'text')
    return ''


def _usage(data):
    usage = data.get('usage') or {}
    if not isinstance(usage, dict):
        return Usage()
    return Usage(usage.get('prompt_tokens'), usage.get('completion_tokens'), usage.get('total_tokens'))


class OpenAICompatProvider:
    """POST `{base_url}/chat/completions`; retries per `RetryPolicy` with an injectable `sleep`."""

    def __init__(self, base_url, model, api_key='', *, timeout_s=120.0, retry=None, opener=None,
                 supports_json_mode=True, text_only=False, extra_body=None, name='openai-compat',
                 max_response_bytes=8 * 1024 * 1024, sleep=time.sleep, clock=time.monotonic):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self._api_key = api_key or ''
        self.timeout_s = timeout_s
        self.retry = retry if retry is not None else RetryPolicy()
        self._opener = opener
        self.supports_json_mode = supports_json_mode
        self.text_only = text_only
        self.extra_body = dict(extra_body) if extra_body else None
        self.name = name
        self.max_response_bytes = max_response_bytes
        self._sleep = sleep
        self._clock = clock

    # ------------------------------------------------------------------ request building

    def build_body(self, request):
        """The JSON body for `request`; `extra_body` is shallow-merged last."""
        params = request.params
        messages = []
        if request.system:
            messages.append({'role': 'system', 'content': request.system})
        messages.extend({'role': m.role, 'content': _message_content(m)} for m in request.messages)
        body = {'model': self.model, 'messages': messages}
        for key in ('temperature', 'top_p', 'seed'):
            value = getattr(params, key)
            if value is not None:
                body[key] = value
        if params.stop:
            body['stop'] = list(params.stop)
        body['max_tokens'] = params.max_tokens
        if params.json_mode and self.supports_json_mode:
            body['response_format'] = {'type': 'json_object'}
        body['stream'] = False
        if self.extra_body:
            body.update(self.extra_body)
        return body

    # ------------------------------------------------------------------ provider protocol

    def complete(self, request):
        if self.text_only and request.has_images():
            raise ProviderError(f'provider {self.name!r} is text-only but the request carries images',
                                kind='images_unsupported')
        body = self.build_body(request)
        response, attempts = run_with_retry(self.retry, lambda: self._once(body), sleep=self._sleep)
        return replace(response, attempts=attempts)

    def _once(self, body):
        req = json_request(self.base_url + '/chat/completions', body, auth_headers(self._api_key))
        start = self._clock()
        data = request_json(self._opener, req, timeout_s=self.timeout_s, max_bytes=self.max_response_bytes,
                            retry_status=self.retry.retry_status)
        latency_ms = int((self._clock() - start) * 1000)
        return self._parse(data, latency_ms)

    def _parse(self, data, latency_ms):
        try:
            choice = data['choices'][0]
            content = choice.get('message', {}).get('content')
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError('response lacks choices[0].message', kind='provider') from None
        finish_reason = choice.get('finish_reason')
        if finish_reason == 'length':
            raise ProviderError('output truncated at max_tokens', kind='truncated')
        text = _content_text(content).strip()
        if not text:
            raise ProviderError('provider returned no text', retryable=True, kind='empty')
        return Response(text, data.get('model') or self.model, usage=_usage(data), latency_ms=latency_ms,
                        finish_reason=finish_reason, raw=data)

    def health(self, timeout_s=0.0):
        """GET `{base_url}/models`; with `timeout_s > 0`, poll with 1s-doubling backoff (max 30s)."""
        deadline = self._clock() + timeout_s
        delay = 1.0
        while True:
            if self._probe():
                return True
            remaining = deadline - self._clock()
            if timeout_s <= 0 or remaining <= 0:
                return False
            self._sleep(min(delay, remaining))
            delay = min(delay * 2, HEALTH_MAX_BACKOFF_S)

    def _probe(self):
        req = json_request(self.base_url + '/models', None, auth_headers(self._api_key, json_body=False), method='GET')
        try:
            with (self._opener or urlrequest.urlopen)(req, timeout=self.timeout_s) as response:
                return status_ok(response)
        except (OSError, ValueError, http.client.HTTPException):
            return False

    def describe(self):
        return {'kind': 'openai_compat', 'name': self.name, 'base_url': self.base_url, 'model': self.model,
                'timeout_s': self.timeout_s, 'supports_json_mode': self.supports_json_mode,
                'text_only': self.text_only, 'extra_body': self.extra_body}
