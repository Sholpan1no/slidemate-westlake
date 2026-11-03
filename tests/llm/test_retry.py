"""Backoff schedule, Retry-After, and propagation rules of run_with_retry."""
import unittest

from slidemate.llm.base import ProviderError
from slidemate.llm.retry import RetryPolicy, run_with_retry


def failing(n, *, retryable=True, retry_after=None, result='done'):
    """An operation that fails `n` times before returning `result`; also returns its call log."""
    calls = []

    def operation():
        calls.append(len(calls) + 1)
        if len(calls) <= n:
            err = ProviderError('boom', retryable=retryable, kind='provider')
            if retry_after is not None:
                err.retry_after = retry_after
            raise err
        return result
    return operation, calls


class FixedRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class RetryTests(unittest.TestCase):
    def test_default_policy(self):
        policy = RetryPolicy()
        self.assertEqual((policy.max_attempts, policy.base_s, policy.cap_s, policy.jitter), (5, 1.0, 60.0, True))
        self.assertEqual(policy.retry_status, (408, 409, 425, 429, 500, 502, 503, 504))

    def test_success_first_try(self):
        sleeps = []
        operation, calls = failing(0)
        self.assertEqual(run_with_retry(RetryPolicy(), operation, sleep=sleeps.append), ('done', 1))
        self.assertEqual((calls, sleeps), ([1], []))

    def test_backoff_sequence_without_jitter(self):
        sleeps = []
        operation, calls = failing(3)
        policy = RetryPolicy(max_attempts=5, base_s=1.0, cap_s=60.0, jitter=False)
        self.assertEqual(run_with_retry(policy, operation, sleep=sleeps.append), ('done', 4))
        self.assertEqual(sleeps, [1.0, 2.0, 4.0])
        self.assertEqual(calls, [1, 2, 3, 4])

    def test_cap_bounds_delay(self):
        sleeps = []
        operation, _ = failing(3)
        run_with_retry(RetryPolicy(max_attempts=4, base_s=10.0, cap_s=15.0, jitter=False), operation, sleep=sleeps.append)
        self.assertEqual(sleeps, [10.0, 15.0, 15.0])

    def test_full_jitter_scales_by_rng(self):
        sleeps = []
        operation, _ = failing(3)
        run_with_retry(RetryPolicy(max_attempts=4, jitter=True), operation, sleep=sleeps.append, rng=FixedRng(0.25))
        self.assertEqual(sleeps, [0.25, 0.5, 1.0])

    def test_default_rng_keeps_delay_within_backoff(self):
        sleeps = []
        operation, _ = failing(2)
        run_with_retry(RetryPolicy(max_attempts=3, base_s=1.0, jitter=True), operation, sleep=sleeps.append)
        self.assertEqual(len(sleeps), 2)
        self.assertTrue(0.0 <= sleeps[0] <= 1.0 and 0.0 <= sleeps[1] <= 2.0)

    def test_retry_after_overrides_backoff(self):
        sleeps = []
        operation, _ = failing(1, retry_after=2.5)
        result, attempts = run_with_retry(RetryPolicy(jitter=False), operation, sleep=sleeps.append)
        self.assertEqual((result, attempts, sleeps), ('done', 2, [2.5]))

    def test_retry_after_clamped_to_cap(self):
        sleeps = []
        operation, _ = failing(1, retry_after=3600.0)
        run_with_retry(RetryPolicy(cap_s=60.0), operation, sleep=sleeps.append)
        self.assertEqual(sleeps, [60.0])

    def test_non_retryable_propagates_immediately(self):
        sleeps = []
        operation, calls = failing(3, retryable=False)
        with self.assertRaises(ProviderError) as caught:
            run_with_retry(RetryPolicy(max_attempts=5), operation, sleep=sleeps.append)
        self.assertEqual((calls, sleeps, caught.exception.attempts), ([1], [], 1))

    def test_exhaustion_reraises_last_error_without_final_sleep(self):
        sleeps = []
        operation, calls = failing(10)
        with self.assertRaises(ProviderError) as caught:
            run_with_retry(RetryPolicy(max_attempts=3, jitter=False), operation, sleep=sleeps.append)
        self.assertEqual(calls, [1, 2, 3])
        self.assertEqual(sleeps, [1.0, 2.0])
        self.assertEqual(caught.exception.attempts, 3)
        self.assertTrue(caught.exception.retryable)

    def test_single_attempt_policy_never_sleeps(self):
        sleeps = []
        operation, calls = failing(1)
        with self.assertRaises(ProviderError):
            run_with_retry(RetryPolicy(max_attempts=1), operation, sleep=sleeps.append)
        self.assertEqual((calls, sleeps), ([1], []))

    def test_other_exceptions_are_not_retried(self):
        def operation():
            raise RuntimeError('not a provider error')
        with self.assertRaises(RuntimeError):
            run_with_retry(RetryPolicy(), operation, sleep=lambda s: None)


if __name__ == '__main__':
    unittest.main()
