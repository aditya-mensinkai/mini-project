"""
Turbulence estimation router (Phase 2b).
"""

import logging
from typing import Any

import numpy as np
from fastapi import APIRouter, Request
from api.schemas.phase2 import EstimateRequest, EstimateResponse
from api.utils.errors import NotFoundError, InvalidInputError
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


@router.post("/estimate")
@track_run(run_type="estimate")
async def estimate(request: Request, body: EstimateRequest) -> dict[str, Any]:
    """
    Estimate turbulence parameters (r0, tau0, wind speed) from Zernike time series.

    Internally reconstructs slopes -> Zernike series using the specified method,
    then estimates r0 from variance, tau0 from PSD fit, and wind speed from
    cross-correlation.

    Returns: r0_m, tau0_s, tau0_direct_s, wind_speed_ms, greenwood_freq_hz,
    per_mode_tau0_s, PSD curve, and data_source.
    """
    from temporal.turbulence_param import TurbulenceParameterEstimator

    source_service = get_source_service(request)
    pipeline = request.app.state.pipeline_service

    # Validate frame range
    try:
        n_frames = source_service.get_n_frames(body.source_id)
    except FileNotFoundError:
        raise NotFoundError("source", body.source_id)

    if body.frame_start < 0 or body.frame_end >= n_frames:
        raise InvalidInputError(f"Frame range [{body.frame_start}, {body.frame_end}] out of bounds [0, {n_frames-1}]")

    n_frames_range = body.frame_end - body.frame_start + 1
    if n_frames_range < 20:
        raise InvalidInputError(f"Frame range too short ({n_frames_range} frames). Minimum 20 frames required for PSD fit.")

    # Get dt_s
    if body.dt_s is not None:
        dt_s = body.dt_s
        dt_s_assumed = dt_s
    else:
        try:
            dt_s = source_service.get_dt_s(body.source_id)
            dt_s_assumed = None
        except ValueError:
            raise InvalidInputError("dt_s is required for uploaded sources (unknown frame rate)")

    # Get Zernike time series (cached per source, method, frame_range)
    zernike_series = source_service.get_zernike_time_series(
        body.source_id,
        (body.frame_start, body.frame_end),
        method=body.method
    )

    # Check data source
    has_ground_truth = source_service.has_ground_truth(body.source_id)
    data_source = "synthetic" if has_ground_truth else "uploaded"

    # Estimate parameters
    sim_cfg = pipeline.config["sim"]
    estimator = TurbulenceParameterEstimator(
        wavelength=sim_cfg["wavelength_m"],
        D=sim_cfg["aperture_diameter_m"],
        dt=dt_s,
        n_subapertures=sim_cfg["n_subapertures"],
    )

    params = estimator.fit(zernike_series)

    # Compute per-mode tau0 and PSD
    from profiling.temporal_psd import compute_temporal_psd, fit_von_karman_temporal_psd, compute_tau0_per_mode

    per_mode_tau0 = compute_tau0_per_mode(zernike_series, dt_s, sim_cfg["aperture_diameter_m"], params["r0_m"])

    # Compute PSD for a representative mode (e.g., mode 4, first higher-order)
    mode_idx = 3  # 0-indexed, so mode j=4 (Noll index)
    freq, psd = compute_temporal_psd(zernike_series, mode_idx, dt_s)
    fg_hz, sigma2_fit = fit_von_karman_temporal_psd(freq, psd)

    return EstimateResponse(
        r0_m=params["r0_m"],
        r0_m_std=params.get("r0_m_std"),
        tau0_s=params["tau0_s"],
        tau0_s_std=params.get("tau0_s_std"),
        tau0_direct_s=params["tau0_direct_s"],
        wind_speed_ms=params["wind_speed_ms"],
        greenwood_freq_hz=params["greenwood_freq_hz"],
        per_mode_tau0_s=per_mode_tau0.tolist(),
        psd_frequencies_hz=freq.tolist(),
        psd_values=psd.tolist(),
        psd_fitted_knee_hz=fg_hz,
        data_source=data_source,
        n_frames_used=n_frames_range,
        dt_s_assumed=dt_s_assumed,
    ).model_dump()
