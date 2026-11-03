"""Request/Response types and the Provider protocol shared by every transport."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from typing import Callable, Protocol, runtime_checkable

from slidemate.core.types import ImageRef, to_dict


@dataclass(frozen=True)
class GenerationParams:
    temperature: float | None = None
    top_p: float | None = None
    seed: int | None = None
    max_tokens: int = 3000
    json_mode: bool = False
    stop: tuple[str, ...] = ()

    def to_dict(self):
        return to_dict(self)


@dataclass(frozen=True)
class Message:
    role: str                                   # system | user | assistant
    text: str
    images: tuple[ImageRef, ...] = ()


@dataclass(frozen=True)
class Request:
    system: str
    messages: tuple[Message, ...]
    params: GenerationParams = field(default_factory=GenerationParams)
    tag: str = ''                               # agent name; recorded, not sent, not in fingerprint

    def canonical(self):
        return {'system': self.system,
                'messages': [{'role': m.role, 'text': m.text, 'images': [i.sha256 for i in m.images]} for m in self.messages],
                'params': self.params.to_dict()}

    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.canonical(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def prompt_sha(self):
        return hashlib.sha256(self.system.encode()).hexdigest()

    def image_shas(self):
        return [i.sha256 for m in self.messages for i in m.images]

    def has_images(self):
        return any(m.images for m in self.messages)

    def with_params(self, **changes):
        return replace(self, params=replace(self.params, **changes))


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None

    def to_dict(self):
        return to_dict(self)


@dataclass(frozen=True)
class Response:
    text: str
    model: str
    usage: Usage = field(default_factory=Usage)
    latency_ms: int = 0
    finish_reason: str | None = None
    raw: dict | None = field(default=None, repr=False, compare=False)
    cached: bool = False
    attempts: int = 1                           # transport attempts including retries


class ProviderError(Exception):
    """Transport or contract failure. `message` never contains the upstream body or a key."""

    def __init__(self, message, *, status=None, retryable=False, kind='provider', retry_after=None, attempts=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.retryable = retryable
        self.kind = kind                        # provider | timeout | truncated | images_unsupported | auth | rate_limit | empty
        self.retry_after = retry_after          # seconds, from a Retry-After header
        self.attempts = attempts                # transport attempts made before giving up


@runtime_checkable
class Provider(Protocol):
    name: str

    def complete(self, request: Request) -> Response: ...

    def health(self, timeout_s: float = 0.0) -> bool: ...

    def describe(self) -> dict: ...


Opener = Callable[..., object]
