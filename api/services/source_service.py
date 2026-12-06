"""
Source service: manage simulations and uploads, cache slopes and ground truth to NPZ.
"""

from __future__ import annotations

import logging
import hashlib
import json
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

import numpy as np
import uuid

logger = logging.getLogger(__name__)


@dataclass
class SimulationSource:
    """Metadata for a cached simulation."""
    sim_id: str
    config_hash: str
    seed: int
    r0_m: float
    n_frames: int
    n_zernike: int
    n_subapertures: int
    grid_size: int
    wavelength_m: float
    dt_s: float
    created_at: str


@dataclass
class UploadSource:
    """Metadata for a cached upload."""
    upload_id: str
    n_frames: int
    n_subapertures: int
    frame_shape: tuple  # (n_sub, n_sub)
    dt_s: Optional[float]  # None for uploaded (unknown frame rate)
    created_at: str


class SourceService:
    """Service for managing simulation and upload sources."""

    def __init__(self, cache_dir: Path, pipeline_service):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.pipeline = pipeline_service
        self.config = pipeline_service.config
        self.sources = {}  # Metadata cache: {sim_id or upload_id -> metadata}

    def _load_config_hash(self) -> str:
        """Hash the current config for reproducibility checking."""
        config_str = json.dumps(self.config, sort_keys=True, default=str)
        return hashlib.md5(config_str.encode()).hexdigest()[:8]

    def create_simulation(self, seed: int, n_frames: int, r0_override: Optional[float] = None) -> str:
        """
        Generate a synthetic simulation and cache slopes + ground truth.

        Returns sim_id.
        """
        from sim.dataset_gen import generate_dataset, load_dataset

        sim_id = f"sim_{uuid.uuid4().hex[:8]}"
        cache_path = self.cache_dir / f"{sim_id}.npz"

        # Generate dataset to a temp H5
        import tempfile
        temp_h5 = tempfile.NamedTemporaryFile(suffix=".h5", delete=False)
        temp_h5_path = temp_h5.name
        temp_h5.close()

        try:
            # Build config for generation
            gen_config = dict(self.config)
            if r0_override is not None:
                gen_config["turbulence"]["r0_m"] = r0_override

            logger.info(f"Generating simulation {sim_id}: n_frames={n_frames}, seed={seed}, r0={gen_config['turbulence']['r0_m']}")

            # Generate
            generate_dataset(gen_config, n_frames=n_frames, output_path=temp_h5_path, seed=seed)

            # Load
            data = load_dataset(temp_h5_path)

            # Extract and cache to NPZ
            slopes_x = data["slopes"][:, 0, :, :]  # (n_frames, n_sub, n_sub)
            slopes_y = data["slopes"][:, 1, :, :]
            zernike_coeffs = data["zernike_coeffs"]  # (n_frames, n_zernike)
            phase_maps = data["phase_maps"]  # (n_frames, N, N)

            np.savez(
                cache_path,
                slopes_x=slopes_x,
                slopes_y=slopes_y,
                zernike_coeffs=zernike_coeffs,
                phase_maps=phase_maps,
                r0_m=data["attrs"].get("r0_m", self.config["turbulence"]["r0_m"]),
                seed=seed,
                config_hash=self._load_config_hash(),
            )

            logger.info(f"Cached simulation {sim_id} to {cache_path}")

            # Store metadata
            sim_cfg = self.config["sim"]
            self.sources[sim_id] = SimulationSource(
                sim_id=sim_id,
                config_hash=self._load_config_hash(),
                seed=seed,
                r0_m=data["attrs"].get("r0_m", self.config["turbulence"]["r0_m"]),
                n_frames=n_frames,
                n_zernike=sim_cfg["n_zernike"],
                n_subapertures=sim_cfg["n_subapertures"],
                grid_size=sim_cfg["grid_size"],
                wavelength_m=sim_cfg["wavelength_m"],
                dt_s=sim_cfg["dt_s"],
                created_at=str(np.datetime64('now')),
            )

            return sim_id

        finally:
            # Clean up temp H5
            Path(temp_h5_path).unlink(missing_ok=True)

    def get_slopes(self, source_id: str, frame_index: Optional[int] = None) -> tuple[np.ndarray, np.ndarray]:
        """
        Load slopes from cache for a single frame or all frames.

        Returns (slopes_x, slopes_y):
        - If frame_index is set: (n_sub, n_sub) each
        - Otherwise: (n_frames, n_sub, n_sub) each
        """
        cache_path = self.cache_dir / f"{source_id}.npz"

        if not cache_path.exists():
            raise FileNotFoundError(f"Source {source_id} not found at {cache_path}")

        data = np.load(cache_path)
        slopes_x = data["slopes_x"]
        slopes_y = data["slopes_y"]

        if frame_index is not None:
            return slopes_x[frame_index], slopes_y[frame_index]
        else:
            return slopes_x, slopes_y

    def get_ground_truth(self, source_id: str, frame_index: int) -> Optional[np.ndarray]:
        """
        Load ground truth (phase_maps and zernike_coeffs) for a simulation.

        Returns zernike_coeffs (n_zernike,) or None if not available (upload).
        """
        cache_path = self.cache_dir / f"{source_id}.npz"

        if not cache_path.exists():
            return None

        data = np.load(cache_path)

        # Only simulations have ground truth
        if "zernike_coeffs" in data:
            return data["zernike_coeffs"][frame_index]
        return None

    def get_phase_map_ground_truth(self, source_id: str, frame_index: int) -> Optional[np.ndarray]:
        """Get ground truth phase map (N, N) in radians, or None."""
        cache_path = self.cache_dir / f"{source_id}.npz"

        if not cache_path.exists():
            return None

        data = np.load(cache_path)

        if "phase_maps" in data:
            return data["phase_maps"][frame_index]
        return None

    def get_zernike_time_series(self, source_id: str, frame_range: tuple[int, int], method: str = "svd") -> np.ndarray:
        """
        Load or compute Zernike time series from cached slopes.

        Parameters
        ----------
        source_id : str
        frame_range : (start, end) inclusive, 0-indexed
        method : "svd" | "mmse" | "cnn"

        Returns
        -------
        zernike_series : (n_frames, n_zernike)
        """
        cache_key = f"{source_id}_zernike_{method}_{frame_range[0]}_{frame_range[1]}.npz"
        cache_path = self.cache_dir / cache_key

        # Return cached if available
        if cache_path.exists():
            data = np.load(cache_path)
            return data["zernike_series"]

        # Compute: load slopes and reconstruct
        from api.services.reconstruction_service import ReconstructionService

        slopes_x, slopes_y = self.get_slopes(source_id)
        start, end = frame_range

        recon_service = ReconstructionService(self.pipeline)
        n_frames = end - start + 1
        n_zernike = self.config["sim"]["n_zernike"]
        zernike_series = np.zeros((n_frames, n_zernike))

        for i, frame_idx in enumerate(range(start, end + 1)):
            if method == "svd":
                zernike_series[i], _ = recon_service.reconstruct_svd(slopes_x[frame_idx], slopes_y[frame_idx])
            elif method == "mmse":
                zernike_series[i], _ = recon_service.reconstruct_mmse(slopes_x[frame_idx], slopes_y[frame_idx])
            elif method == "cnn":
                zernike_series[i], _ = recon_service.reconstruct_cnn(slopes_x[frame_idx], slopes_y[frame_idx])
            else:
                raise ValueError(f"Unknown method: {method}")

        # Cache the result
        np.savez(cache_path, zernike_series=zernike_series)

        return zernike_series

    def get_dt_s(self, source_id: str) -> float:
        """Get dt_s for a source (simulation or upload)."""
        if source_id in self.sources:
            metadata = self.sources[source_id]
            if isinstance(metadata, SimulationSource):
                return metadata.dt_s
            elif isinstance(metadata, UploadSource):
                if metadata.dt_s is None:
                    raise ValueError(f"Upload {source_id} has unknown dt_s; must be provided explicitly")
                return metadata.dt_s

        # Try to load from cache NPZ
        cache_path = self.cache_dir / f"{source_id}.npz"
        if cache_path.exists():
            data = np.load(cache_path)
            if "dt_s" in data:
                return float(data["dt_s"])

        raise ValueError(f"Source {source_id} not found")

    def get_n_frames(self, source_id: str) -> int:
        """Get number of frames in a source."""
        slopes_x, _ = self.get_slopes(source_id)
        return slopes_x.shape[0]

    def has_ground_truth(self, source_id: str) -> bool:
        """Check if source has ground truth (simulation only)."""
        cache_path = self.cache_dir / f"{source_id}.npz"
        if cache_path.exists():
            data = np.load(cache_path)
            return "zernike_coeffs" in data
        return False
