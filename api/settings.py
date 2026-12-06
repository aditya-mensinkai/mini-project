"""
API settings via Pydantic v2 with environment variable support.
"""

from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field


class APISettings(BaseSettings):
    """Configuration for the FastAPI backend."""

    # Paths
    config_path: str = Field(default="config.yaml", description="Path to pipeline config")
    models_dir: Path = Field(default=Path("models"), description="Directory containing model checkpoints")
    results_dir: Path = Field(default=Path("results"), description="Directory for results")
    uploads_dir: Path = Field(default=Path("data/uploads"), description="Directory for uploaded files")
    cache_dir: Path = Field(default=Path("results/api_cache"), description="Directory for API cache")

    # CORS
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:3000",
            "http://localhost:5173",
            "http://localhost:8501",
            "http://localhost:8000",
        ],
        description="CORS allowed origins"
    )

    # Upload limits
    max_upload_mb: int = Field(default=500, description="Max upload size in MB")
    max_frames_per_upload: int = Field(default=10000, description="Max frames per upload")

    # Latency testing
    latency_default_runs: int = Field(default=200, description="Default latency benchmark runs")
    latency_max_runs: int = Field(default=2000, description="Max latency benchmark runs")
    latency_warmup_runs: int = Field(default=10, description="Warmup runs for latency")

    # Device
    device: str = Field(default="cpu", description="PyTorch device (cpu or cuda)")

    # Logging
    log_level: str = Field(default="INFO", description="Log level")

    # Read-only config: disables PUT /api/config (judging build)
    read_only_config: bool = Field(default=False, description="Disable config updates")

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


def get_settings() -> APISettings:
    return APISettings()
