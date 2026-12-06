"""
Reconstruction router (Phase 2a).
"""

import logging
from typing import Any

import numpy as np
from fastapi import APIRouter, Request
from api.schemas.phase2 import ReconstructRequest, ReconstructResponse, ReconstructAllResponse
from api.utils.errors import NotFoundError, CheckpointNotFoundError
from api.services.run_tracking import track_run

logger = logging.getLogger(__name__)

router = APIRouter()


def get_source_service(request: Request):
    """Get source service from app state."""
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


@router.post("/reconstruct")
@track_run(run_type="reconstruct")
async def reconstruct(request: Request, body: ReconstructRequest) -> dict[str, Any]:
    """
    Reconstruct wavefront from slopes using specified method(s).

    Returns Zernike coefficients, downsampled phase map, RMS WFE (piston-excluded, nm),
    Strehl (Maréchal), latency_ms, and data_source.

    If method="all", returns results for all available methods.
    """
    from api.services.reconstruction_service import ReconstructionService

    source_service = get_source_service(request)
    pipeline = request.app.state.pipeline_service

    # Get slopes
    try:
        slopes_x, slopes_y = source_service.get_slopes(body.source_id, frame_index=body.frame_index)
    except FileNotFoundError:
        raise NotFoundError("source", body.source_id)

    # Check if source has ground truth
    has_ground_truth = source_service.has_ground_truth(body.source_id)
    data_source = "synthetic" if has_ground_truth else "uploaded"

    recon_service = ReconstructionService(pipeline)
    wavelength = pipeline.config["sim"]["wavelength_m"]

    methods = ["svd", "mmse", "cnn"] if body.method == "all" else [body.method]
    results = {}

    for method in methods:
        try:
            if method == "svd":
                zernike_coeffs, latency_ms = recon_service.reconstruct_svd(slopes_x, slopes_y)
            elif method == "mmse":
                zernike_coeffs, latency_ms = recon_service.reconstruct_mmse(slopes_x, slopes_y)
            elif method == "cnn":
                if not pipeline.has_cnn():
                    raise CheckpointNotFoundError("CNN")
                zernike_coeffs, latency_ms = recon_service.reconstruct_cnn(slopes_x, slopes_y)
            else:
                continue

            # Compute phase map
            phase_map = recon_service._zernike_to_phase_map(zernike_coeffs)
            phase_map_ds = recon_service.downsample_phase_map(phase_map, max_size=64)

            # Compute metrics (piston-excluded)
            rms_wfe_nm = recon_service._compute_piston_excluded_rms(zernike_coeffs, wavelength)
            strehl = recon_service._compute_strehl(zernike_coeffs)

            results[method] = ReconstructResponse(
                method=method,
                zernike_coeffs=zernike_coeffs.tolist(),
                phase_map_shape=phase_map_ds.shape,
                phase_map_values=phase_map_ds.flatten().tolist(),
                rms_wfe_nm=rms_wfe_nm,
                strehl=strehl,
                latency_ms=latency_ms,
                data_source=data_source,
            )
        except CheckpointNotFoundError:
            # Skip unavailable methods
            continue

    if body.method == "all":
        return ReconstructAllResponse(results=results).model_dump()
    else:
        return results[body.method].model_dump()
