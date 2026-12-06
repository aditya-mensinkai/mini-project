"""
Health check and service status endpoint.
"""

import hashlib
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
import numpy as np
import torch
import platform

router = APIRouter()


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


def _git_commit() -> str | None:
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


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """
    Health check endpoint. Returns:
    - status: "ok" or "degraded"
    - uptime: seconds since startup
    - versions: Python, NumPy, PyTorch, Pydantic
    - centroid_backend: "c_ext" or "python"
    - models_loaded: dict of model availability
    - checkpoint_shas: sha256 prefixes of model checkpoints
    - git_commit: current git HEAD
    """
    service = request.app.state.pipeline_service
    settings = request.app.state.settings
    startup_time = request.app.state.startup_time

    uptime_s = time.time() - startup_time

    # Determine status
    status = "ok"
    if not service.models_loaded["cnn"]:
        status = "degraded"  # CNN available but recommended

    return {
        "status": status,
        "uptime_s": uptime_s,
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "torch": torch.__version__,
        },
        "centroid_backend": service.centroid_backend,
        "models_loaded": service.models_loaded,
        "device": str(service.device),
        "checkpoint_shas": _checkpoint_shas(settings.models_dir),
        "git_commit": _git_commit(),
        "api_version": "0.1.0",
    }
