"""Request bodies for the API (responses are plain dicts for flexibility)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SimulateRequest(BaseModel):
    r0_m: float | None = Field(None, gt=0, le=5)
    wind_speed_ms: float | None = Field(None, ge=0, le=100)
    n_frames: int = Field(30, ge=1, le=200)
    seed: int = 42
    flux_photons: float | None = Field(None, ge=1, le=1e7)
    readout_noise_e: float | None = Field(None, ge=0, le=100)


class FrameRequest(BaseModel):
    source_id: str
    frame_index: int = 0


class ReconstructRequest(FrameRequest):
    method: str = "svd"          # svd | mmse | cnn


class EstimateRequest(BaseModel):
    source_id: str


class ClosedLoopRequest(BaseModel):
    r0_m: float | None = Field(None, gt=0, le=5)
    wind_speed_ms: float | None = Field(None, ge=0, le=100)
    n_frames: int = Field(60, ge=5, le=200)
    gain: float = Field(0.5, gt=0, le=1)
    seed: int = 7
    controller: str = "integrator"   # open | integrator | lqg_predictive
    method: str = "svd"              # svd | mmse
