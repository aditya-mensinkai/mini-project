"""
Criteria API (Phase 4d).

GET /api/criteria - derive the list from the README Evaluation Criteria table
(9 rows). Each item: {criterion, status, evidence, code_location,
verify_endpoint, checked_at, duration_ms}. Cached 60 s. A failing check never
500s the endpoint — status:"error" plus a message.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Request

from api.services.criteria_service import CriteriaService

logger = logging.getLogger(__name__)

router = APIRouter()

_criteria_service: CriteriaService | None = None


def _get_criteria_service(request: Request) -> CriteriaService:
    global _criteria_service
    if _criteria_service is None:
        _criteria_service = CriteriaService(
            pipeline_service=request.app.state.pipeline_service,
            settings=request.app.state.settings,
        )
    return _criteria_service


@router.get("/criteria")
def get_criteria(request: Request) -> dict[str, Any]:
    """Evaluate all README criteria and return results."""
    service = _get_criteria_service(request)
    items = service.evaluate_all()
    return {"criteria": items}
