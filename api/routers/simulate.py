"""
Simulation and frame management endpoints (Phase 2c).
"""

import logging
from typing import Optional

from fastapi import APIRouter, Request
from api.schemas.phase2 import SimulateRequest, SimulateResponse, FrameUploadResponse
from api.utils.errors import NotFoundError
from api.services.run_tracking import track_run

logger = logging.getLogger(__name__)

router = APIRouter()


def get_source_service(request: Request):
    """Get or create source service from app state."""
    if not hasattr(request.app.state, "source_service"):
        from api.services.source_service import SourceService
        from pathlib import Path
        settings = request.app.state.settings
        source_service = SourceService(
            cache_dir=settings.cache_dir,
            pipeline_service=request.app.state.pipeline_service,
        )
        request.app.state.source_service = source_service
    return request.app.state.source_service


@router.post("/simulate")
@track_run(run_type="simulate")
async def simulate(request: Request, body: SimulateRequest) -> SimulateResponse:
    """
    Generate a synthetic simulation with the specified parameters.

    Parameters:
    - seed: Random seed for reproducibility
    - n_frames: Number of frames to generate
    - r0_override: Optionally override the config r0_m

    Returns sim_id and metadata. Slopes and ground truth are cached to
    results/api_cache/<sim_id>.npz for all subsequent calls.
    """
    source_service = get_source_service(request)

    sim_id = source_service.create_simulation(
        seed=body.seed,
        n_frames=body.n_frames,
        r0_override=body.r0_override,
    )

    sim_cfg = request.app.state.pipeline_service.config["sim"]

    return SimulateResponse(
        sim_id=sim_id,
        n_frames=body.n_frames,
        n_subapertures=sim_cfg["n_subapertures"],
        n_zernike=sim_cfg["n_zernike"],
        grid_size=sim_cfg["grid_size"],
        r0_m=body.r0_override or request.app.state.pipeline_service.config["turbulence"]["r0_m"],
        seed=body.seed,
        has_ground_truth=True,
    )


@router.get("/frames/{source_id}/{frame_index}")
async def get_frame(request: Request, source_id: str, frame_index: int) -> dict:
    """
    Get a single frame by source and index.

    Returns frame metadata (shape, source_id, index).
    For PNG rendering of the frame, use the web frontend.
    """
    source_service = get_source_service(request)

    try:
        n_frames = source_service.get_n_frames(source_id)
    except FileNotFoundError:
        raise NotFoundError("source", source_id)

    if frame_index < 0 or frame_index >= n_frames:
        raise NotFoundError("frame", f"{source_id}[{frame_index}]")

    slopes_x, slopes_y = source_service.get_slopes(source_id, frame_index=frame_index)

    return {
        "source_id": source_id,
        "frame_index": frame_index,
        "shape": list(slopes_x.shape),  # Convert tuple to list for JSON
        "slopes_x_min": float(slopes_x.min()),
        "slopes_x_max": float(slopes_x.max()),
        "slopes_y_min": float(slopes_y.min()),
        "slopes_y_max": float(slopes_y.max()),
    }
