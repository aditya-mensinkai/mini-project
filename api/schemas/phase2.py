"""
Pydantic schemas for Phase 2 endpoints.
"""

from pydantic import BaseModel, Field
from typing import Optional, List


class SimulateRequest(BaseModel):
    """Request to generate synthetic simulation."""
    seed: int = Field(default=42, description="Random seed for reproducibility")
    n_frames: int = Field(default=100, ge=10, le=10000, description="Number of frames to generate")
    r0_override: Optional[float] = Field(default=None, ge=0.01, le=1.0, description="Override r0_m for this simulation")


class SimulateResponse(BaseModel):
    """Response from simulation generation."""
    sim_id: str
    n_frames: int
    n_subapertures: int
    n_zernike: int
    grid_size: int
    r0_m: float
    seed: int
    has_ground_truth: bool = True


class FrameUploadResponse(BaseModel):
    """Response from frame upload."""
    upload_id: str
    n_frames: int
    frame_shape: tuple  # (n_sub, n_sub)
    n_subapertures: int


class ReconstructRequest(BaseModel):
    """Request for wavefront reconstruction."""
    source_id: str = Field(description="sim_id or upload_id")
    frame_index: int = Field(ge=0, description="Frame index (0-based)")
    method: str = Field(default="svd", description="svd | mmse | cnn | all")


class ReconstructResponse(BaseModel):
    """Single reconstruction result."""
    method: str
    zernike_coeffs: List[float]
    phase_map_shape: tuple  # (H, W)
    phase_map_values: List[float]  # Flattened, downsampled
    rms_wfe_nm: float  # Piston-excluded, in nm
    strehl: float  # Maréchal approximation
    latency_ms: float
    data_source: str  # "synthetic" or "uploaded"


class ReconstructAllResponse(BaseModel):
    """Response when method="all"."""
    results: dict[str, ReconstructResponse]  # {method -> result}
    residual_vs_method: Optional[dict[str, float]] = None  # Optional RMS WFE ratios


class EstimateRequest(BaseModel):
    """Request for turbulence parameter estimation."""
    source_id: str
    frame_start: int = Field(ge=0, description="Start frame index")
    frame_end: int = Field(ge=0, description="End frame index (inclusive)")
    method: str = Field(default="svd", description="svd | mmse | cnn")
    dt_s: Optional[float] = Field(default=None, description="Frame rate (required for uploads, optional for sims)")


class EstimateResponse(BaseModel):
    """Turbulence parameters response."""
    r0_m: float
    r0_m_std: Optional[float] = None
    tau0_s: float  # From higher-order modes (j>=4)
    tau0_s_std: Optional[float] = None
    tau0_direct_s: float  # 0.314 * r0 / wind_speed cross-check
    wind_speed_ms: float
    greenwood_freq_hz: float
    per_mode_tau0_s: List[float]  # tau0 per mode j=1..n_zernike
    psd_frequencies_hz: List[float]
    psd_values: List[float]
    psd_fitted_knee_hz: float
    data_source: str  # "synthetic" or "uploaded"
    n_frames_used: int
    dt_s_assumed: Optional[float] = None  # Echoed only if explicitly provided for uploads


class ActuatorRequest(BaseModel):
    """Request for actuator command generation."""
    source_id: str
    frame_index: int = Field(ge=0)
    method: str = Field(default="svd", description="svd | mmse | cnn")


class ActuatorResponse(BaseModel):
    """Actuator commands response."""
    actuator_commands_um: List[float]
    actuator_commands_m: List[float]
    actuator_positions_x: List[float]  # Normalized [-1, 1]
    actuator_positions_y: List[float]
    n_actuators: int
    clipped_flags: List[bool]  # True where abs(cmd) >= stroke_limit_um
    n_clipped: int
    stroke_limit_um: float
    coupling: float
    data_source: str
