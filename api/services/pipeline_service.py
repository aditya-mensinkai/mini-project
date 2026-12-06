"""
Pipeline service: singleton that loads config, models, and cached objects once at startup.
"""

from __future__ import annotations

import logging
import sys
import json
from pathlib import Path
from typing import Optional

import numpy as np
import torch
import yaml

from api.utils.errors import CheckpointNotFoundError, ModelMismatchError

logger = logging.getLogger(__name__)


class PipelineService:
    """Singleton service holding pipeline state: config, models, geometry."""

    _instance: Optional[PipelineService] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config_path: str = "config.yaml", models_dir: str = "models", device: str = "cpu"):
        # Only initialize once
        if hasattr(self, "_initialized"):
            return

        self._initialized = True
        self.device = torch.device(device)
        self.config: dict = {}
        self.models_dir = Path(models_dir)
        self.centroid_backend: str = "python"
        self.models_loaded: dict[str, bool] = {
            "svd": False,
            "mmse": False,
            "cnn": False,
            "lstm": False,
        }

        # Load config
        self._load_config(config_path)

        # Build cached objects
        self._build_zernike_basis()
        self._build_svd_matrices()
        self._build_dm_geometry()
        self._detect_centroid_backend()
        self._try_load_checkpoints()

    def _load_config(self, config_path: str) -> None:
        """Load and validate config from YAML."""
        try:
            with open(config_path, "r") as f:
                self.config = yaml.safe_load(f)
            logger.info(f"Loaded config from {config_path}")
        except FileNotFoundError:
            logger.error(f"Config file not found: {config_path}")
            raise

    def _build_zernike_basis(self) -> None:
        """Build Zernike basis once."""
        from reconstruction.zernike import zernike_basis

        n_zernike = self.config["sim"]["n_zernike"]
        grid_size = self.config["sim"]["grid_size"]

        self.zernike_basis = zernike_basis(n_zernike, grid_size)
        logger.info(f"Built Zernike basis: {n_zernike} modes, {grid_size}×{grid_size} grid")

    def _build_svd_matrices(self) -> None:
        """Build SVD pseudo-inverse and modal reconstructor once."""
        from reconstruction.classical import ModalReconstructor
        from sim.shwfs import SHWFSSensor

        sim_cfg = self.config["sim"]
        recon_cfg = self.config["reconstruction"]

        sensor = SHWFSSensor(
            n_subapertures=sim_cfg["n_subapertures"],
            pixels_per_subaperture=sim_cfg["detector_pixels_per_subaperture"],
            focal_length=sim_cfg["focal_length_m"],
            pitch=sim_cfg["mla_pitch_m"],
            wavelength=sim_cfg["wavelength_m"],
        )

        self.modal_reconstructor = ModalReconstructor(
            sensor,
            self.zernike_basis,
            sim_cfg["n_zernike"],
            recon_cfg["svd_condition_number"],
        )
        logger.info("Built ModalReconstructor (SVD)")
        self.models_loaded["svd"] = True

    def _build_dm_geometry(self) -> None:
        """Build DM controller and actuator geometry once."""
        from actuator.dm_command import DMController

        self.dm_controller = DMController(self.config)
        logger.info(f"Built DMController: {self.dm_controller.n_actuators} actuators")

    def _detect_centroid_backend(self) -> None:
        """Try to import C extension; fall back to Python."""
        try:
            import centroid_cog
            self.centroid_backend = "c_ext"
            logger.info("Detected C centroid extension")
        except ImportError:
            self.centroid_backend = "python"
            logger.warning("C centroid extension not available; using Python fallback")

    def _try_load_checkpoints(self) -> None:
        """Load CNN and LSTM checkpoints if they exist."""
        cnn_path = self.models_dir / "cnn_reconstructor.pt"
        lstm_path = self.models_dir / "temporal_model.pt"

        # CNN
        if cnn_path.exists():
            try:
                self._load_cnn_checkpoint(cnn_path)
                self.models_loaded["cnn"] = True
                logger.info(f"Loaded CNN checkpoint from {cnn_path}")
            except Exception as e:
                logger.warning(f"Failed to load CNN checkpoint: {e}")
                self.models_loaded["cnn"] = False
        else:
            logger.warning(f"CNN checkpoint not found: {cnn_path}")
            self.models_loaded["cnn"] = False

        # LSTM
        if lstm_path.exists():
            try:
                self._load_lstm_checkpoint(lstm_path)
                self.models_loaded["lstm"] = True
                logger.info(f"Loaded LSTM checkpoint from {lstm_path}")
            except Exception as e:
                logger.warning(f"Failed to load LSTM checkpoint: {e}")
                self.models_loaded["lstm"] = False
        else:
            logger.warning(f"LSTM checkpoint not found: {lstm_path}")
            self.models_loaded["lstm"] = False

    def _load_cnn_checkpoint(self, checkpoint_path: Path) -> None:
        """Load and validate CNN checkpoint."""
        from reconstruction.cnn_model import UNetReconstructor, CNNReconstructor

        checkpoint = torch.load(checkpoint_path, map_location=self.device)

        # Load metadata if available
        config_arch = self.config["reconstruction"]["cnn_architecture"]
        saved_arch = checkpoint.get("architecture", "UNet")

        if config_arch != saved_arch:
            raise ModelMismatchError(config_arch, saved_arch)

        # Load model
        if config_arch == "UNet":
            model = UNetReconstructor(
                in_channels=self.config["reconstruction"]["cnn_input_channels"],
                n_zernike=self.config["reconstruction"]["cnn_output_size"],
            )
        else:
            model = CNNReconstructor(
                in_channels=self.config["reconstruction"]["cnn_input_channels"],
                n_sub=self.config["sim"]["n_subapertures"],
                n_zernike=self.config["reconstruction"]["cnn_output_size"],
            )

        model.load_state_dict(checkpoint["model_state_dict"])
        model.to(self.device)
        model.eval()
        self.cnn_model = model

    def _load_lstm_checkpoint(self, checkpoint_path: Path) -> None:
        """Load LSTM checkpoint."""
        from temporal.train_temporal import load_trained_temporal_model

        self.lstm_model = load_trained_temporal_model(str(checkpoint_path), self.config, self.device)

    def get_config(self) -> dict:
        """Return current config."""
        return self.config

    def update_config(self, updates: dict) -> dict:
        """
        Safely update config with whitelisted keys.
        Returns dict of changed keys.
        """
        WHITELIST = {
            "r0_m",
            "L0_m",
            "n_layers",
            "layer_altitudes_m",
            "layer_cn2_weights",
            "layer_wind_speeds_ms",
            "layer_wind_directions_deg",
            "photon_noise",
            "readout_noise_e",
            "flux_photons_per_frame",
            "loop_gain",
            "n_frames",
            "control_method",
        }

        changed = {}

        def _nested_update(obj: dict, updates: dict, path: str = "") -> None:
            """Recursively update nested config."""
            for key, value in updates.items():
                full_key = f"{path}.{key}" if path else key
                # Check if it's whitelisted as a full path or just the key
                is_whitelisted = full_key in WHITELIST or key in WHITELIST

                if is_whitelisted:
                    old = obj.get(key)
                    obj[key] = value
                    if old != value:
                        changed[full_key] = {"old": old, "new": value}
                elif isinstance(value, dict) and isinstance(obj.get(key), dict):
                    # Recursively update nested dicts
                    _nested_update(obj[key], value, full_key)

        # Update turbulence config (most common case)
        if "turbulence" in updates:
            _nested_update(self.config["turbulence"], updates["turbulence"], "turbulence")

        # Update other top-level keys
        for key in list(updates.keys()):
            if key != "turbulence":
                if key in WHITELIST:
                    old = self.config.get(key)
                    self.config[key] = updates[key]
                    if old != updates[key]:
                        changed[key] = {"old": old, "new": updates[key]}

        # Rebuild affected caches based on what changed
        if any("r0" in k or "L0" in k or "cn2" in k for k in changed):
            logger.info("Turbulence parameters changed; will rebuild on next use")
        if any("control" in k or "loop" in k for k in changed):
            logger.info("Control parameters changed")

        return changed

    def has_cnn(self) -> bool:
        return self.models_loaded["cnn"]

    def has_lstm(self) -> bool:
        return self.models_loaded["lstm"]


def get_pipeline_service(config_path: str = "config.yaml", models_dir: str = "models", device: str = "cpu") -> PipelineService:
    """Get or create the singleton pipeline service."""
    return PipelineService(config_path=config_path, models_dir=models_dir, device=device)
