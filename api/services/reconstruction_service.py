"""
Reconstruction service: wraps SVD, MMSE, and CNN reconstructors.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

import numpy as np
import torch

from api.utils.errors import CheckpointNotFoundError, ModelMismatchError, InvalidInputError

logger = logging.getLogger(__name__)


class ReconstructionService:
    """Service for phase-to-Zernike reconstruction via multiple methods."""

    def __init__(self, pipeline_service):
        self.pipeline = pipeline_service
        self.config = pipeline_service.config
        self.device = pipeline_service.device

    def _zernike_to_phase_map(self, zernike_coeffs: np.ndarray) -> np.ndarray:
        """Convert Zernike coeffs (n_zernike,) to phase map using basis."""
        return np.tensordot(zernike_coeffs, self.pipeline.zernike_basis, axes=(0, 0))

    def _compute_piston_excluded_rms(self, zernike_coeffs: np.ndarray, wavelength: float) -> float:
        """
        Compute RMS WFE in nm, excluding piston (mode 0).
        Uses modes 1–n (Noll indices 2–37).
        RMS WFE (nm) = sqrt(sum(a_j^2 for j>=1)) * wavelength / (2*pi) * 1e9
        """
        # Exclude piston (index 0)
        coeffs_no_piston = zernike_coeffs[1:]
        rms_rad = np.sqrt(np.sum(coeffs_no_piston ** 2))
        rms_m = rms_rad * wavelength / (2.0 * np.pi)
        rms_nm = rms_m * 1e9
        return float(rms_nm)

    def _compute_strehl(self, zernike_coeffs: np.ndarray) -> float:
        """
        Maréchal approximation: Strehl ≈ exp(-(2π*σ_wfe/λ)^2) where
        σ_wfe is RMS WFE (piston-excluded, in metres).
        """
        from sim.shwfs import SHWFSSensor

        wavelength = self.config["sim"]["wavelength_m"]
        rms_m = self._compute_piston_excluded_rms(zernike_coeffs, wavelength) * 1e-9
        strehl = float(np.exp(-(2.0 * np.pi * rms_m / wavelength) ** 2))
        return strehl

    def reconstruct_svd(self, slopes_x: np.ndarray, slopes_y: np.ndarray) -> tuple[np.ndarray, float]:
        """
        Reconstruct via SVD. Returns (zernike_coeffs, latency_ms).
        Input slopes: (n_sub, n_sub)
        """
        t0 = time.perf_counter()
        zernike_coeffs = self.pipeline.modal_reconstructor.reconstruct(slopes_x, slopes_y)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return zernike_coeffs, latency_ms

    def reconstruct_mmse(self, slopes_x: np.ndarray, slopes_y: np.ndarray) -> tuple[np.ndarray, float]:
        """
        Reconstruct via MMSE. Returns (zernike_coeffs, latency_ms).
        """
        from reconstruction.bayesian import MMSEReconstructor
        from sim.shwfs import SHWFSSensor

        # Build MMSE reconstructor on-the-fly or cache it
        if not hasattr(self, "_mmse_reconstructor"):
            sim_cfg = self.config["sim"]
            recon_cfg = self.config["reconstruction"]

            sensor = SHWFSSensor(
                n_subapertures=sim_cfg["n_subapertures"],
                pixels_per_subaperture=sim_cfg["detector_pixels_per_subaperture"],
                focal_length=sim_cfg["focal_length_m"],
                pitch=sim_cfg["mla_pitch_m"],
                wavelength=sim_cfg["wavelength_m"],
            )

            self._mmse_reconstructor = MMSEReconstructor(
                self.pipeline.modal_reconstructor.modal_matrix,
                r0=self.config["turbulence"]["r0_m"],
                D=sim_cfg["aperture_diameter_m"],
                wavelength=sim_cfg["wavelength_m"],
            )
            self._sensor = sensor

        # Get valid mask
        valid_mask = self._sensor.get_valid_subaperture_mask()

        t0 = time.perf_counter()
        zernike_coeffs = self._mmse_reconstructor.reconstruct(slopes_x, slopes_y, valid_mask)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return zernike_coeffs, latency_ms

    def reconstruct_cnn(self, slopes_x: np.ndarray, slopes_y: np.ndarray) -> tuple[np.ndarray, float]:
        """
        Reconstruct via CNN. Returns (zernike_coeffs, latency_ms).
        Input slopes: (n_sub, n_sub)
        """
        if not self.pipeline.has_cnn():
            raise CheckpointNotFoundError("CNN")

        # Stack into (2, n_sub, n_sub) tensor
        slopes_tensor = torch.tensor(
            np.stack([slopes_x, slopes_y], axis=0),
            dtype=torch.float32,
            device=self.device,
        ).unsqueeze(0)  # (1, 2, n_sub, n_sub)

        t0 = time.perf_counter()
        with torch.no_grad():
            zernike_tensor = self.pipeline.cnn_model(slopes_tensor)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        zernike_coeffs = zernike_tensor.cpu().numpy()[0]  # (n_zernike,)
        return zernike_coeffs, latency_ms

    def downsample_phase_map(self, phase_map: np.ndarray, max_size: int = 64) -> np.ndarray:
        """Downsample phase map to <= max_size x max_size."""
        h, w = phase_map.shape
        if h <= max_size and w <= max_size:
            return phase_map
        scale = max(h, w) / max_size
        new_h, new_w = int(h / scale), int(w / scale)
        from scipy import ndimage
        return ndimage.zoom(phase_map, (new_h / h, new_w / w), order=1)

    def round_floats(self, arr: np.ndarray, sig_figs: int = 4) -> np.ndarray:
        """Round array to N significant figures."""
        return np.round(arr, sig_figs)
