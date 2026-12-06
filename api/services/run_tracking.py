"""
Run-tracking decorator for compute endpoints.

Hooks every compute endpoint (simulate, reconstruct, estimate, actuators,
closed-loop, latency) so that params + summary are recorded to the run store
without duplicating SQLite logic in routers.
"""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import Request

logger = logging.getLogger(__name__)

# Response keys that are safe/useful to store as the run summary.
SUMMARY_KEYS = {
    "status",
    "rms_wfe_nm",
    "strehl",
    "latency_ms",
    "r0_m",
    "tau0_s",
    "tau0_direct_s",
    "wind_speed_ms",
    "greenwood_freq_hz",
    "n_actuators",
    "n_clipped",
    "stroke_limit_um",
    "coupling",
    "centroid_backend",
    "target_ms",
    "speedup_c_vs_python",
    "meets_target",
    "contended",
}


def _compute_config_hash(config: dict) -> str:
    config_str = json.dumps(config, sort_keys=True, default=str)
    return hashlib.md5(config_str.encode()).hexdigest()[:8]


def _git_commit() -> Optional[str]:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=1,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


def _checkpoint_shas(models_dir: Path) -> dict[str, str]:
    shas: dict[str, str] = {}
    if not models_dir.exists():
        return shas
    for pt in sorted(models_dir.glob("*.pt")):
        try:
            shas[pt.name] = hashlib.sha256(pt.read_bytes()).hexdigest()[:16]
        except OSError:
            shas[pt.name] = "unreadable"
    return shas


def _extract_body_params(args: tuple, kwargs: dict) -> dict:
    """Find the first Pydantic BaseModel argument (the request body)."""
    for arg in list(args) + list(kwargs.values()):
        if hasattr(arg, "model_dump"):
            try:
                return arg.model_dump()
            except Exception:
                return {}
    return {}


def _extract_summary(response: Any) -> dict:
    if not isinstance(response, dict):
        return {"status": "ok"}
    summary = {}
    for key in SUMMARY_KEYS:
        if key in response:
            value = response[key]
            if isinstance(value, (list, dict)):
                continue  # keep summary scalar-only
            summary[key] = value
    if not summary:
        summary = {"status": "ok"}
    return summary


def track_run(run_type: str):
    """
    Decorator for compute endpoints. Records params + summary to the run store
    after the handler completes, including duration_ms.

    The decorated function must receive `request: Request` as an argument.
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            request: Optional[Request] = kwargs.get("request")
            if request is None:
                request = next(
                    (a for a in args if isinstance(a, Request)), None
                )
            run_store = request.app.state.run_store
            pipeline = request.app.state.pipeline_service
            settings = request.app.state.settings

            params = _extract_body_params(args, kwargs)

            start = time.perf_counter()
            response = await func(*args, **kwargs)
            duration_ms = (time.perf_counter() - start) * 1000.0

            summary = _extract_summary(response)

            source_id = params.get("source_id")
            data_source = (
                params.get("data_source")
                or (response.get("data_source") if isinstance(response, dict) else None)
            )

            try:
                run_store.create_run(
                    run_type=run_type,
                    params=params,
                    summary=summary,
                    source_id=source_id,
                    data_source=data_source,
                    config_hash=_compute_config_hash(pipeline.config),
                    git_commit=_git_commit(),
                    checkpoint_shas=_checkpoint_shas(settings.models_dir),
                    artifact_path=None,
                    duration_ms=duration_ms,
                )
            except Exception as exc:  # never break the endpoint for tracking
                logger.warning("run tracking failed for %s: %s", run_type, exc)

            return response

        return wrapper

    return decorator
