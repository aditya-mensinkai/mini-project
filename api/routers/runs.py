"""
Run store API (Phase 4a).

GET /api/runs          - list runs (limit, offset, type filter)
GET /api/runs/{id}     - get a single run
DELETE /api/runs/{id}  - delete a run (204); deletes artifact only if inside
                         results/api_cache (path-safety check).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Query, Request, Response

logger = logging.getLogger(__name__)

router = APIRouter()

# Allowed artifact root: only files inside results/api_cache may be deleted.
ARTIFACT_ROOT = Path("results/api_cache").resolve()


def _is_under_cache(artifact_path: Optional[str]) -> bool:
    if not artifact_path:
        return False
    try:
        resolved = Path(artifact_path).resolve()
    except Exception:
        return False
    return ARTIFACT_ROOT in resolved.parents or resolved == ARTIFACT_ROOT


@router.get("/runs")
def list_runs(
    request: Request,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    type: Optional[str] = Query(default=None, description="Filter by run type"),
) -> dict[str, Any]:
    """List run records, newest first."""
    run_store = request.app.state.run_store
    runs = run_store.list_runs(limit=limit, offset=offset, run_type=type)
    return {"runs": runs, "limit": limit, "offset": offset}


@router.get("/runs/{run_id}")
def get_run(request: Request, run_id: str) -> dict[str, Any]:
    """Get a single run record by id."""
    run_store = request.app.state.run_store
    run = run_store.get_run(run_id)
    if run is None:
        from api.utils.errors import NotFoundError

        raise NotFoundError("run", run_id)
    return run


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(request: Request, run_id: str) -> Response:
    """
    Delete a run record. The artifact file is deleted only if its resolved path
    is inside results/api_cache. Never deletes preset, benchmark, or upload files
    still referenced by other runs.
    """
    run_store = request.app.state.run_store
    deleted = run_store.delete_run(run_id)
    if not deleted:
        from api.utils.errors import NotFoundError

        raise NotFoundError("run", run_id)
    return Response(status_code=204)
