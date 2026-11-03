"""Append-only JSONL response cache keyed by provider description and request fingerprint."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import threading
from pathlib import Path

from .base import ProviderError, Response, Usage

USAGE_KEYS = ('prompt_tokens', 'completion_tokens', 'total_tokens')


def _utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def _slug(describe_json, model):
    safe = re.sub(r'[^A-Za-z0-9._-]+', '-', model or 'model').strip('.-') or 'model'
    return f'{safe}-{hashlib.sha256(describe_json.encode()).hexdigest()[:8]}'


class CachedProvider:
    """Replays identical requests from `directory/<slug>/*.jsonl`; `inner=None` is replay-only.

    All shards in the slug directory are indexed on first use, so Slurm array tasks writing their own
    `shard` share hits. Failures are never cached.
    """

    def __init__(self, inner, directory, *, shard='local', enabled=True, name=None):
        self.inner = inner
        self.directory = Path(directory)
        self.shard = shard
        self.enabled = enabled
        self.name = name or (inner.name if inner is not None else 'replay')
        described = inner.describe() if inner is not None else None
        self._describe_json = json.dumps(described, sort_keys=True) if described is not None else None
        self.slug = _slug(self._describe_json, described.get('model')) if described is not None else None
        self._index = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ keys and index

    @property
    def slug_dir(self):
        return self.directory / self.slug if self.slug else self.directory

    @property
    def shard_path(self):
        return self.slug_dir / f'{self.shard}.jsonl'

    def key_for(self, request):
        """sha256 of the inner provider's description plus the request fingerprint (None for replay)."""
        if self._describe_json is None:
            return None
        return hashlib.sha256((self._describe_json + request.fingerprint()).encode()).hexdigest()

    def _ensure_index(self):
        if self._index is not None:
            return
        index = {}
        files = sorted(self.slug_dir.glob('*.jsonl')) if self.slug else sorted(self.directory.rglob('*.jsonl'))
        for path in files:
            with open(path, encoding='utf-8') as fh:
                for line in fh:
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue                # a partial line from an interrupted writer
                    if isinstance(entry, dict) and entry.get('fingerprint'):
                        self._remember(index, entry)
        self._index = index

    def _remember(self, index, entry):
        index[entry.get('key') or ''] = entry
        index['fp:' + entry['fingerprint']] = entry

    def _lookup(self, request):
        key = self.key_for(request)
        return self._index.get(key) if key else self._index.get('fp:' + request.fingerprint())

    # ------------------------------------------------------------------ provider protocol

    def complete(self, request):
        if not self.enabled:
            return self._fetch(request)
        with self._lock:
            self._ensure_index()
            entry = self._lookup(request)
        if entry is not None:
            return self._replay(entry)
        response = self._fetch(request)
        self._store(request, response)
        return response

    def _fetch(self, request):
        if self.inner is None:
            raise ProviderError(f'replay cache has no entry for tag {request.tag!r}', kind='cache_miss')
        return self.inner.complete(request)

    def _replay(self, entry):
        usage = entry.get('usage') or {}
        return Response(entry['text'], entry.get('model') or '', usage=Usage(*(usage.get(k) for k in USAGE_KEYS)),
                        latency_ms=0, finish_reason=entry.get('finish_reason'), cached=True)

    def _store(self, request, response):
        entry = {'key': self.key_for(request), 'fingerprint': request.fingerprint(), 'prompt_sha': request.prompt_sha(),
                 'model': response.model, 'text': response.text, 'usage': response.usage.to_dict(),
                 'finish_reason': response.finish_reason, 'latency_ms': response.latency_ms, 'ts': _utcnow()}
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + '\n'
        with self._lock:
            self.slug_dir.mkdir(parents=True, exist_ok=True)
            with open(self.shard_path, 'a', encoding='utf-8') as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            self._remember(self._index, entry)

    def health(self, timeout_s=0.0):
        return True if self.inner is None else self.inner.health(timeout_s)

    def describe(self):
        if self.inner is None:
            return {'kind': 'replay', 'cache': True}
        return dict(self.inner.describe(), cache=True)
