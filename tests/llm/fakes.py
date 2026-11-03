"""Fake urllib openers and responses; no test in this package touches the network."""
import email.message
import io
import json
from urllib import error

from slidemate.core.types import ImageRef
from slidemate.llm.base import GenerationParams, Message, Request

PNG = b'\x89PNG\r\n\x1a\n' + bytes(range(16))
SECRET_KEY = 'SECRET-KEY-MOCK'
SENSITIVE_BODY = b'{"error": "SENSITIVE upstream body"}'


def image(data=PNG):
    return ImageRef.from_bytes(data, 'image/png', 4, 4)


def request(text='Hello', system='Be brief.', tag='curator', images=(), **params):
    return Request(system, (Message('user', text, tuple(images)),), GenerationParams(**params), tag)


def headers(**items):
    msg = email.message.Message()
    for key, value in items.items():
        msg[key.replace('_', '-')] = str(value)
    return msg


class FakeResponse:
    """What `opener(req, timeout=...)` returns: a context manager with `read`, `status`, `headers`."""

    def __init__(self, payload, status=200, hdrs=None):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self._body = io.BytesIO(raw)
        self.status = status
        self.headers = hdrs if hdrs is not None else headers()

    def read(self, n=-1):
        return self._body.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._body.close()
        return False


def http_error(code, body=SENSITIVE_BODY, **hdrs):
    return error.HTTPError('https://example.invalid/v1', code, 'error', headers(**hdrs), io.BytesIO(body))


def chat_reply(text='OK', finish='stop', usage=None, model=None, content=None):
    data = {'choices': [{'finish_reason': finish,
                         'message': {'role': 'assistant', 'content': text if content is None else content}}]}
    if usage is not None:
        data['usage'] = usage
    if model:
        data['model'] = model
    return data


class FakeOpener:
    """Each call takes the next outcome (the last repeats); outcomes are dicts, bytes, exceptions,
    `FakeResponse` instances, or callables `req -> FakeResponse`. Records `(request, timeout)`."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def __call__(self, req, timeout=None):
        self.requests.append((req, timeout))
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        if isinstance(outcome, FakeResponse):
            return outcome
        if callable(outcome):
            return outcome(req)
        return FakeResponse(outcome)

    @property
    def calls(self):
        return len(self.requests)

    def body(self, index=-1):
        return json.loads(self.requests[index][0].data)

    def header(self, name, index=-1):
        return self.requests[index][0].get_header(name)


class Clock:
    """Fake monotonic clock whose `sleep` advances time and records the delays."""

    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds
