"""
Latency measurement router (Phase 3).
"""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Request, Query
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter()

# Global lock for serializing compute-heavy operations
_compute_lock = asyncio.Lock()

from api.services.run_tracking import track_run
from api.utils.rate_limit import LATENCY_LIMITER


@router.get("/latency")
@track_run(run_type="latency")
async def latency(
    request: Request,
    n_runs: int = Query(default=200, ge=1, le=2000),
    warmup_runs: int = Query(default=10, ge=0, le=100)
) -> dict[str, Any]:
    """
    Measure end-to-end latency for pipeline compute paths.

    Returns per-stage timing (mean, p50, p95, p99, max) for:
    - C centroid + SVD reconstruction
    - Python centroid + SVD reconstruction
    - C centroid + CNN reconstruction (if available)

    Timing is serialized with a global lock. If another compute operation
    is running, sets contended:true in the response.
    """
    from api.services.latency_service import LatencyService

    pipeline = request.app.state.pipeline_service

    # Rate limit
    if not LATENCY_LIMITER.allow():
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": "rate_limited",
                    "message": "Too many requests to /api/latency",
                    "detail": "Try again in a few seconds.",
                }
            },
        )

    # Try to acquire lock without blocking
    contended = _compute_lock.locked()

    async with _compute_lock:
        latency_service = LatencyService(pipeline)

        # Run measurement in threadpool to avoid blocking event loop
        from concurrent.futures import ThreadPoolExecutor
        import asyncio

        loop = asyncio.get_event_loop()
        with ThreadPoolExecutor(max_workers=1) as executor:
            result = await loop.run_in_executor(
                executor,
                latency_service.measure_latency,
                n_runs,
                warmup_runs
            )

        result["contended"] = contended
        return result
