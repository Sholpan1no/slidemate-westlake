"""OpenAI Responses transport, kept for the app's existing cloud configuration."""
from __future__ import annotations

import time
from dataclasses import replace

from ._http import auth_headers, json_request, request_json
from .base import ProviderError, Response, Usage
from .retry import RetryPolicy, run_with_retry


def extract_output_text(data):
    """`output_text` when present, else the joined `output_text`/`refusal` parts of message items."""
    if isinstance(data.get('output_text'), str):
        return data['output_text'].strip()
    return '\n'.join(c.get('text', c.get('refusal', '')) for item in data.get('output', [])
                     if item.get('type') == 'message' for c in item.get('content', [])
                     if c.get('type') in ('output_text', 'refusal')).strip()


def _usage(data):
    usage = data.get('usage') or {}
    if not isinstance(usage, dict):
        return Usage()
    return Usage(usage.get('input_tokens'), usage.get('output_tokens'), usage.get('total_tokens'))


class ResponsesProvider:
    """POST `{api_base}/responses` with `store: False`; no retry unless a policy is given."""

    def __init__(self, api_base, model, api_key, *, timeout_s=90.0, opener=None, retry=None,
                 name='openai-responses', max_response_bytes=8 * 1024 * 1024, sleep=time.sleep):
        self.api_base = api_base.rstrip('/')
        self.model = model
        self._api_key = api_key or ''
        self.timeout_s = timeout_s
        self._opener = opener
        self.retry = retry if retry is not None else RetryPolicy(max_attempts=1)
        self.name = name
        self.max_response_bytes = max_response_bytes
        self._sleep = sleep

    def build_body(self, request):
        params = request.params
        items = []
        for m in request.messages:
            content = [{'type': 'input_text', 'text': m.text}]
            content.extend({'type': 'input_image', 'image_url': img.data_url(), 'detail': 'auto'} for img in m.images)
            items.append({'role': m.role, 'content': content})
        body = {'model': self.model, 'instructions': request.system, 'input': items,
                'max_output_tokens': params.max_tokens, 'store': False, 'stream': False}
        if params.temperature is not None:
            body['temperature'] = params.temperature
        if params.top_p is not None:
            body['top_p'] = params.top_p
        if params.json_mode:
            body['text'] = {'format': {'type': 'json_object'}}
        return body

    def complete(self, request):
        body = self.build_body(request)
        response, attempts = run_with_retry(self.retry, lambda: self._once(body), sleep=self._sleep)
        return replace(response, attempts=attempts)

    def _once(self, body):
        req = json_request(self.api_base + '/responses', body, auth_headers(self._api_key))
        start = time.monotonic()
        data = request_json(self._opener, req, timeout_s=self.timeout_s, max_bytes=self.max_response_bytes,
                            retry_status=self.retry.retry_status)
        latency_ms = int((time.monotonic() - start) * 1000)
        if not isinstance(data, dict):
            raise ProviderError('response is not a JSON object', kind='provider')
        status = data.get('status')
        if status in ('incomplete', 'failed'):
            raise ProviderError(f'response status {status}', kind='truncated')
        text = extract_output_text(data)
        if not text:
            raise ProviderError('provider returned no text', retryable=True, kind='empty')
        return Response(text, data.get('model') or self.model, usage=_usage(data), latency_ms=latency_ms,
                        finish_reason=status, raw=data)

    def health(self, timeout_s=0.0):
        return True

    def describe(self):
        return {'kind': 'responses', 'name': self.name, 'api_base': self.api_base, 'model': self.model,
                'timeout_s': self.timeout_s}
