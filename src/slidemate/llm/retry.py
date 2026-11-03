"""Bounded retry with exponential backoff and full jitter for `ProviderError`."""
from __future__ import annotations

import random
import time
from dataclasses import dataclass

from .base import ProviderError

DEFAULT_RETRY_STATUS = (408, 409, 425, 429, 500, 502, 503, 504)


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 5
    base_s: float = 1.0
    cap_s: float = 60.0
    jitter: bool = True
    retry_status: tuple[int, ...] = DEFAULT_RETRY_STATUS

    def delay(self, attempt, rng):
        """Seconds to wait after failed attempt number `attempt` (1-based)."""
        delay = min(self.cap_s, self.base_s * 2 ** (attempt - 1))
        return delay * rng.random() if self.jitter else delay


def run_with_retry(policy, operation, *, sleep=time.sleep, rng=None):
    """Call `operation()` until it returns; retry retryable `ProviderError`s per `policy`.

    Returns `(result, attempts)`. A `retry_after` attribute on the error (seconds) overrides the
    backoff, clamped to `cap_s`. The last error is re-raised with `attempts` set; no sleep follows it.
    """
    rng = random.Random() if rng is None else rng
    attempt = 0
    while True:
        attempt += 1
        try:
            return operation(), attempt
        except ProviderError as exc:
            exc.attempts = attempt
            if not exc.retryable or attempt >= policy.max_attempts:
                raise
            retry_after = getattr(exc, 'retry_after', None)
            if retry_after is not None:
                delay = min(float(retry_after), policy.cap_s)
            else:
                delay = policy.delay(attempt, rng)
            sleep(max(0.0, delay))
