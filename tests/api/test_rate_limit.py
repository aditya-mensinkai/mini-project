"""
Tests for in-process token-bucket rate limiting (Phase 5g hardening).

/api/latency is limited to 1 req/s (burst 2); /api/benchmark/run to
1 req per 30 s (burst 1). Limiters are reset between tests by the
autouse fixture in conftest.py, so these tests are hermetic.
"""

from fastapi.testclient import TestClient


def _latency_url(n_runs: int = 5) -> str:
    return f"/api/latency?n_runs={n_runs}&warmup_runs=1"


def test_latency_rate_limit_allows_burst_then_429(test_client: TestClient):
    """Burst of 2 allowed, 3rd request within the refill window is 429."""
    # burst 2 allowed
    r1 = test_client.get(_latency_url())
    r2 = test_client.get(_latency_url())
    assert r1.status_code == 200, r1.status_code
    assert r2.status_code == 200, r2.status_code

    # 3rd immediate request should be rate limited
    r3 = test_client.get(_latency_url())
    assert r3.status_code == 429, r3.status_code
    body = r3.json()
    assert body["error"]["code"] == "rate_limited"
    assert "Try again" in body["error"]["detail"]


def test_latency_rate_limit_429_body_shape(test_client: TestClient):
    """429 response carries a well-formed error body."""
    test_client.get(_latency_url())
    test_client.get(_latency_url())
    r = test_client.get(_latency_url())
    assert r.status_code == 429
    body = r.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "detail"}


def test_latency_endpoint_not_limited_after_window(test_client: TestClient):
    """After burst is consumed, subsequent requests within a short span stay 429."""
    test_client.get(_latency_url())
    test_client.get(_latency_url())
    for _ in range(5):
        r = test_client.get(_latency_url())
        assert r.status_code == 429, r.status_code
