"""
In-process rate limiter (Phase 5g hardening).

Token-bucket rate limiter applied per-endpoint to protect compute-heavy routes
(/api/latency, /api/benchmark/run). Simple and dependency-free.
"""

from __future__ import annotations

import time
from threading import Lock


class RateLimiter:
    """Thread-safe token-bucket rate limiter.

    Args:
        rate: maximum requests per second (refill rate).
        burst: maximum burst size.
    """

    def __init__(self, rate: float, burst: int):
        self.rate = rate
        self.burst = burst
        self._tokens = float(burst)
        self._last = time.monotonic()
        self._lock = Lock()

    def allow(self) -> bool:
        """Return True if the request is allowed, False if rate-limited."""
        now = time.monotonic()
        with self._lock:
            elapsed = now - self._last
            self._last = now
            self._tokens = min(self.burst, self._tokens + elapsed * self.rate)
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return True
            return False


# One limiter per compute-heavy endpoint.
# /api/latency: 1 req/s, burst 2 (long-running measurements)
# /api/benchmark/run: 1 req per 30 s, burst 1 (heavy subprocess job)
LATENCY_LIMITER = RateLimiter(rate=1.0, burst=2)
BENCHMARK_LIMITER = RateLimiter(rate=1.0 / 30.0, burst=1)


def reset_all() -> None:
    """Reset all limiters (test helper)."""
    for limiter in (LATENCY_LIMITER, BENCHMARK_LIMITER):
        limiter._tokens = float(limiter.burst)
        limiter._last = time.monotonic()
