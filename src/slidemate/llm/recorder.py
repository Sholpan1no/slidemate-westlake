"""Per-call JSONL ledger (tokens, latency, hashes, errors) around any provider."""
from __future__ import annotations

import contextvars
import datetime
import hashlib
import json
import os
import threading
import time
from pathlib import Path

from .base import ProviderError


def _utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')


class RecordingProvider:
    """Appends one line per call to `path`; `item_context` names the experiment item being processed."""

    def __init__(self, inner, path, *, run_id, item_context=None, store_text=False):
        self.inner = inner
        self.path = Path(path)
        self.run_id = run_id
        self.item_context = item_context
        self.store_text = store_text
        self.name = inner.name
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _item_id(self):
        ctx = self.item_context
        if ctx is None:
            return None
        if isinstance(ctx, contextvars.ContextVar):
            return ctx.get(None)
        return ctx()

    def complete(self, request):
        start = time.monotonic()
        try:
            response = self.inner.complete(request)
        except Exception as exc:                 # logged, then re-raised unchanged
            self._write(request, None, exc, int((time.monotonic() - start) * 1000))
            raise
        self._write(request, response, None, response.latency_ms)
        return response

    def _write(self, request, response, exc, latency_ms):
        text = response.text if response is not None else None
        entry = {'ts': _utcnow(), 'run_id': self.run_id, 'item_id': self._item_id(), 'tag': request.tag,
                 'provider': self.inner.name,
                 'model': response.model if response is not None else self.inner.describe().get('model'),
                 'request_sha': request.fingerprint(), 'prompt_sha': request.prompt_sha(),
                 'image_shas': request.image_shas(), 'params': request.params.to_dict(), 'latency_ms': latency_ms,
                 'usage': response.usage.to_dict() if response is not None else None,
                 'cached': response.cached if response is not None else False,
                 'attempts': response.attempts if response is not None else getattr(exc, 'attempts', None),
                 'status': 'ok' if exc is None else 'error',
                 'error_kind': None if exc is None else getattr(exc, 'kind', type(exc).__name__),
                 'error_message': None if exc is None else (exc.message if isinstance(exc, ProviderError) else str(exc)),
                 'response_sha': hashlib.sha256(text.encode()).hexdigest() if text is not None else None,
                 'text_chars': len(text) if text is not None else None}
        if self.store_text:
            entry['text'] = text
        line = json.dumps(entry, ensure_ascii=False) + '\n'
        with self._lock:
            with open(self.path, 'a', encoding='utf-8') as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())

    def health(self, timeout_s=0.0):
        return self.inner.health(timeout_s)

    def describe(self):
        return self.inner.describe()
