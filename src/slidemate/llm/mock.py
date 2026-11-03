"""Scripted provider for tests and dry runs: answers keyed by `request.tag`."""
from __future__ import annotations

import threading
from collections.abc import Sequence

from .base import ProviderError, Response


class MockProvider:
    """`script` maps a tag to a string, a sequence consumed in order (last repeats), or a callable."""

    def __init__(self, script=None, *, model='mock-model', name='mock', latency_ms=0):
        self.script = dict(script or {})
        self.model = model
        self.name = name
        self.latency_ms = latency_ms
        self.calls = []
        self.counts = {}
        self._lock = threading.Lock()

    def complete(self, request):
        with self._lock:
            self.calls.append(request)
            self.counts[request.tag] = count = self.counts.get(request.tag, 0) + 1
            entry = self._entry(request.tag)
            if isinstance(entry, Sequence) and not isinstance(entry, str):
                if not entry:
                    raise ProviderError(f'empty script for tag {request.tag!r}')
                entry = entry[min(count, len(entry)) - 1]
        text = entry(request) if callable(entry) else entry
        if not isinstance(text, str):
            raise ProviderError(f'script for tag {request.tag!r} produced {type(text).__name__}, not text')
        return Response(text, self.model, latency_ms=self.latency_ms, finish_reason='stop')

    def _entry(self, tag):
        if tag in self.script:
            return self.script[tag]
        if '*' in self.script:
            return self.script['*']
        raise ProviderError(f'no scripted answer for tag {tag!r}')

    def health(self, timeout_s=0.0):
        return True

    def describe(self):
        return {'kind': 'mock', 'name': self.name, 'model': self.model}
