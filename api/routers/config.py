"""
Configuration management endpoints: GET and PUT config with validation.
"""

from typing import Any

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter()


class ConfigUpdateRequest(BaseModel):
    """Request body for PUT /api/config."""
    updates: dict[str, Any]


@router.get("/config")
async def get_config(request: Request) -> dict[str, Any]:
    """
    Get the current validated configuration.

    Returns the full config.yaml as a dict.
    """
    service = request.app.state.pipeline_service
    return service.get_config()


@router.put("/config")
async def update_config(request: Request, body: ConfigUpdateRequest) -> dict[str, Any]:
    """
    Update configuration with whitelisted keys.

    Accepts a partial update dict. Only safe keys are updated.
    Returns the changed keys and their old/new values.

    Whitelisted keys:
    - r0_m, L0_m, n_layers, layer_altitudes_m, layer_cn2_weights, layer_wind_speeds_ms, layer_wind_directions_deg
    - photon_noise, readout_noise_e, flux_photons_per_frame
    - loop_gain, n_frames, control_method

    Example:
        PUT /api/config
        {"updates": {"r0_m": 0.2, "control_method": "lqg"}}
    """
    service = request.app.state.pipeline_service
    settings = request.app.state.settings

    if getattr(settings, "read_only_config", False):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "error": {
                    "code": "config_read_only",
                    "message": "PUT /api/config is disabled in read-only mode",
                    "detail": "Set READ_ONLY_CONFIG=false to enable config updates.",
                }
            },
        )

    changed = service.update_config(body.updates)

    return {
        "message": "Config updated",
        "changed": changed,
        "config": service.get_config(),
    }
