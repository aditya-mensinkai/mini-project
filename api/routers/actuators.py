"""
Actuator commands router (Phase 2d).
"""

import logging
from typing import Any

import numpy as np
from fastapi import APIRouter, Request
from api.schemas.phase2 import ActuatorRequest, ActuatorResponse
from api.utils.errors import NotFoundError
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


@router.post("/actuators")
@track_run(run_type="actuators")
async def actuators(request: Request, body: ActuatorRequest) -> dict[str, Any]:
    """
    Generate DM actuator commands from reconstructed wavefront.

    Returns commands in micrometres, actuator positions, clipped flags,
    stroke limit, coupling, and data source.
    """
    from api.services.reconstruction_service import ReconstructionService

    source_service = get_source_service(request)
    pipeline = request.app.state.pipeline_service

    # Get slopes
    try:
        slopes_x, slopes_y = source_service.get_slopes(body.source_id, frame_index=body.frame_index)
    except FileNotFoundError:
        raise NotFoundError("source", body.source_id)

    # Reconstruct to get Zernike coefficients
    recon_service = ReconstructionService(pipeline)

    if body.method == "svd":
        zernike_coeffs, _ = recon_service.reconstruct_svd(slopes_x, slopes_y)
    elif body.method == "mmse":
        zernike_coeffs, _ = recon_service.reconstruct_mmse(slopes_x, slopes_y)
    elif body.method == "cnn":
        zernike_coeffs, _ = recon_service.reconstruct_cnn(slopes_x, slopes_y)
    else:
        zernike_coeffs, _ = recon_service.reconstruct_svd(slopes_x, slopes_y)

    # Convert to actuator commands
    dm = pipeline.dm_controller
    wavelength = pipeline.config["sim"]["wavelength_m"]

    # Phase map from Zernike coefficients (radians)
    phase_rad = np.tensordot(zernike_coeffs, pipeline.zernike_basis, axes=(0, 0))

    # Convert to metres for DM
    phase_m = phase_rad * (wavelength / (2.0 * np.pi))

    # Generate commands (note: wavefront_to_commands expects phase in metres)
    commands_m = dm.wavefront_to_commands(phase_m, dm.mask)
    commands_um = dm.last_commands_um  # Set by wavefront_to_commands

    # Compute clipped flags from pre-clip values
    # Raw commands before clipping
    flat_phase = (phase_m * dm.mask).flatten()
    raw_commands = dm.command_matrix @ flat_phase
    raw_commands = -0.5 * raw_commands  # Conjugate + reflection

    clipped_flags = np.abs(raw_commands) >= dm.stroke_limit_m
    n_clipped = int(np.sum(clipped_flags))

    # Check data source
    has_ground_truth = source_service.has_ground_truth(body.source_id)
    data_source = "synthetic" if has_ground_truth else "uploaded"

    return ActuatorResponse(
        actuator_commands_um=commands_um.tolist(),
        actuator_commands_m=commands_m.tolist(),
        actuator_positions_x=dm.act_x.tolist(),
        actuator_positions_y=dm.act_y.tolist(),
        n_actuators=dm.n_actuators,
        clipped_flags=clipped_flags.tolist(),
        n_clipped=n_clipped,
        stroke_limit_um=dm.stroke_limit_um,
        coupling=dm.coupling,
        data_source=data_source,
    ).model_dump()
