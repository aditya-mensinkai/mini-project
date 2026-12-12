"""
engine.py
=========
Thin orchestration layer over the existing science modules. Nothing here
re-implements physics — it only wires simulator -> reconstructor -> DM the
same way pipeline.py does, and serialises the results for the web UI.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from api.config import ROOT, merged_config

# ---------------------------------------------------------------------------
# Downsampling: phase maps travel to the browser at <=64x64 to keep payloads
# small. 64 is plenty for a heatmap/3D surface; the full 128 grid is unused
# client-side.
# ---------------------------------------------------------------------------
_PHASE_SIZE = 64


def _downsample(arr: np.ndarray, size: int = _PHASE_SIZE) -> list:
    """Stride-sample an (N,N) array down to (size,size) and round for JSON."""
    n = arr.shape[-1]
    step = max(1, n // size)
    out = arr[::step, ::step][:size, :size]
    return np.round(out, 4).tolist()


def _pack_spot_image(sensor, slopes_x: np.ndarray, slopes_y: np.ndarray) -> list:
    """Assemble a full detector image: one spot per valid subaperture."""
    pp = sensor.pix_per_sub
    n = sensor.n_sub
    img = np.zeros((n * pp, n * pp))
    valid = sensor.valid_mask
    for i in range(n):
        for j in range(n):
            if not valid[i, j]:
                continue
            spot = sensor.simulate_spot_image(slopes_x[i, j], slopes_y[i, j])
            img[i * pp:(i + 1) * pp, j * pp:(j + 1) * pp] = spot
    return np.round(img, 4).tolist()


@dataclass
class Engine:
    """Holds the expensive, config-derived objects built once per process."""

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _built: bool = False
    _sources: "OrderedDict[str, dict]" = field(default_factory=OrderedDict, repr=False)

    # --- lazily built components ---
    mod: Any = None          # ModalReconstructor
    mmse: Any = None         # MMSEReconstructor
    dm: Any = None           # DMController
    sensor: Any = None
    basis: Any = None

    def _build(self) -> None:
        from sim.shwfs import SHWFSSensor
        from reconstruction.zernike import zernike_basis
        from reconstruction.classical import ModalReconstructor
        from reconstruction.bayesian import MMSEReconstructor
        from actuator.dm_command import DMController

        cfg = merged_config(None)
        s = cfg["sim"]
        self.sensor = SHWFSSensor(
            n_subapertures=s["n_subapertures"],
            pixels_per_subaperture=s["detector_pixels_per_subaperture"],
            focal_length=s["focal_length_m"],
            pitch=s["mla_pitch_m"],
            wavelength=s["wavelength_m"],
        )
        self.basis = zernike_basis(s["n_zernike"], s["grid_size"])
        self.mod = ModalReconstructor(
            self.sensor, self.basis, s["n_zernike"],
            cfg["reconstruction"]["svd_condition_number"],
        )
        self.mmse = MMSEReconstructor(
            self.mod.modal_matrix,
            r0=cfg["turbulence"]["r0_m"],
            D=s["aperture_diameter_m"],
            wavelength=s["wavelength_m"],
        )
        self.dm = DMController(cfg)
        self._built = True

    def ensure(self) -> "Engine":
        if not self._built:
            with self._lock:
                if not self._built:
                    self._build()
        return self

    # ------------------------------------------------------------------
    # Simulation (cached per source_id)
    # ------------------------------------------------------------------

    def simulate(self, overrides: dict, n_frames: int, seed: int) -> str:
        """Generate n_frames of turbulence + noisy slopes; cache the arrays."""
        self.ensure()
        from sim.turbulence import build_atmosphere_from_config
        from sim.dataset_gen import generate_single_frame

        cfg = merged_config(overrides)
        s = cfg["sim"]
        pixel_scale = s["aperture_diameter_m"] / s["grid_size"]
        atmosphere = build_atmosphere_from_config(cfg, N=s["grid_size"],
                                                  pixel_scale=pixel_scale, seed=seed)

        phases, sx_all, sy_all, zt_all = [], [], [], []
        for _ in range(n_frames):
            atmosphere.evolve(s["dt_s"])
            fr = generate_single_frame(atmosphere, self.sensor, cfg["noise"], None,
                                       s["n_zernike"])
            phases.append(fr["phase_map"])
            sx_all.append(fr["slopes_x"])
            sy_all.append(fr["slopes_y"])
            zt_all.append(fr["zernike_coeffs"])

        source_id = uuid.uuid4().hex[:12]
        self._sources[source_id] = {
            "phases": np.array(phases),
            "slopes_x": np.array(sx_all),
            "slopes_y": np.array(sy_all),
            "zernike_true": np.array(zt_all),
            "config": cfg,
        }
        while len(self._sources) > 4:          # tiny LRU — demo only
            self._sources.popitem(last=False)
        return source_id

    def source(self, source_id: str) -> dict:
        src = self._sources.get(source_id)
        if src is None:
            raise KeyError(source_id)
        return src

    # ------------------------------------------------------------------
    # Per-frame reconstruction / actuators
    # ------------------------------------------------------------------

    def frame_payload(self, source_id: str, index: int) -> dict:
        self.ensure()
        src = self.source(source_id)
        idx = index % src["phases"].shape[0]
        phase_true = src["phases"][idx]
        sx, sy = src["slopes_x"][idx], src["slopes_y"][idx]

        return {
            "index": idx,
            "incoming_phase": _downsample(phase_true),
            "slopes_x": np.round(sx, 4).tolist(),
            "slopes_y": np.round(sy, 4).tolist(),
            "valid_mask": self.sensor.valid_mask.astype(int).tolist(),
            "spot_image": _pack_spot_image(self.sensor, sx, sy),
        }

    def reconstruct(self, source_id: str, index: int, method: str) -> dict:
        self.ensure()
        src = self.source(source_id)
        idx = index % src["phases"].shape[0]
        phase_true = src["phases"][idx]
        sx, sy = src["slopes_x"][idx], src["slopes_y"][idx]

        if method == "mmse":
            coeffs = self.mmse.reconstruct(sx, sy, valid_mask=self.sensor.valid_mask)
        else:
            coeffs = self.mod.reconstruct(sx, sy)

        recon_rad = np.tensordot(coeffs, self.basis, axes=(0, 0))
        mask = self.dm.mask
        err = (recon_rad - phase_true)[mask]
        rms_rad = float(np.sqrt(np.mean((err - err.mean()) ** 2)))  # piston-excluded
        strehl = float(np.exp(-rms_rad ** 2))

        return {
            "method": method,
            "zernike": np.round(coeffs, 5).tolist(),
            "zernike_true": np.round(src["zernike_true"][idx], 5).tolist(),
            "phase_true": _downsample(phase_true),
            "phase_recon": _downsample(recon_rad),
            "error_map": _downsample(recon_rad - phase_true),
            "rms_wfe_nm": rms_rad * (src["config"]["sim"]["wavelength_m"] / (2 * np.pi)) * 1e9,
            "strehl": strehl,
        }

    def actuators(self, source_id: str, index: int, method: str) -> dict:
        self.ensure()
        recon = self.reconstruct(source_id, index, method)
        coeffs = np.array(recon["zernike"])
        cmds_m = self.dm.zernike_to_commands_fast(coeffs, self.basis)
        cmds_um = cmds_m * 1e6
        return {
            "commands_um": np.round(cmds_um, 4).tolist(),
            "act_x": np.round(self.dm.act_x, 4).tolist(),
            "act_y": np.round(self.dm.act_y, 4).tolist(),
            "stroke_limit_um": self.dm.stroke_limit_um,
            "n_actuators": self.dm.n_actuators,
            "n_clipped": int(np.sum(np.abs(cmds_um) >= self.dm.stroke_limit_um - 1e-9)),
        }

    # ------------------------------------------------------------------
    # Closed loop (batch — frontend animates the returned sequence)
    # ------------------------------------------------------------------

    def closed_loop(self, overrides: dict, n_frames: int, gain: float,
                    seed: int, controller: str = "integrator",
                    method: str = "svd") -> dict:
        self.ensure()
        from sim.turbulence import build_atmosphere_from_config
        from sim.phase_screen import (apply_aperture_mask, compute_strehl_ratio,
                                      get_aperture_mask)

        cfg = merged_config(overrides)
        s = cfg["sim"]
        N = s["grid_size"]
        lam = s["wavelength_m"]
        pixel_scale = s["aperture_diameter_m"] / N
        mask = get_aperture_mask(N, "circular")
        atmosphere = build_atmosphere_from_config(cfg, N=N, pixel_scale=pixel_scale, seed=seed)

        predictive = controller == "lqg_predictive"
        open_loop = controller == "open"

        # Predictive path: fit an AR(1) mode model on a short warm-up, then reset.
        pred_A = None
        if predictive:
            warm = np.zeros((min(40, n_frames), s["n_zernike"]))
            for k in range(warm.shape[0]):
                atmosphere.evolve(s["dt_s"])
                ph = apply_aperture_mask(atmosphere.get_integrated_phase_radians(), "circular")
                sx, sy = self.sensor.propagate(ph)
                warm[k] = self.mod.reconstruct(sx, sy)
            pred_A = self._fit_ar1(warm)
            atmosphere.reset()

        self.dm.reset_integrator()

        out = {"times": [], "strehl_open": [], "strehl_closed": [], "strehl_pred": [],
               "rms_open_nm": [], "rms_closed_nm": [], "frames": []}
        prev_coeffs = np.zeros(s["n_zernike"])

        for k in range(n_frames):
            atmosphere.evolve(s["dt_s"])
            phase_rad = atmosphere.get_integrated_phase_radians()
            phase_masked = apply_aperture_mask(phase_rad, "circular")

            # --- open loop: no correction ---
            rms_open = self._rms_rad(phase_masked, mask)
            strehl_open = compute_strehl_ratio(rms_open)

            # --- sensor + reconstruction (SVD or MMSE) ---
            sx, sy = self.sensor.propagate(phase_masked)
            if method == "mmse":
                coeffs = self.mmse.reconstruct(sx, sy, valid_mask=self.sensor.valid_mask)
            else:
                coeffs = self.mod.reconstruct(sx, sy)

            # --- correction: open loop leaves the wavefront untouched; the
            # integrator targets the measured phase; predictive targets the
            # AR(1) one-step-ahead estimate of it.
            if open_loop:
                residual_rad = phase_masked.copy()
                dm_um = [0.0] * self.dm.n_actuators
            else:
                if predictive and pred_A is not None:
                    target_rad = np.tensordot(pred_A * coeffs, self.basis, axes=(0, 0)) * mask
                else:
                    target_rad = phase_masked
                _, residual_m = self.dm.closed_loop_step(
                    target_rad * (lam / (2 * np.pi)), mask, gain=gain)
                residual_rad = residual_m / (lam / (2 * np.pi))
                dm_um = np.round(self.dm._integrator_commands * 1e6, 4).tolist()
            rms_closed = self._rms_rad(residual_rad, mask)
            strehl_closed = compute_strehl_ratio(rms_closed)
            # The predictive controller's correction IS the "closed" result above,
            # so the two agree; the field is kept for API compatibility.
            strehl_pred = strehl_closed

            out["times"].append(round(k * s["dt_s"] * 1000, 3))  # ms
            out["strehl_open"].append(round(strehl_open, 4))
            out["strehl_closed"].append(round(strehl_closed, 4))
            out["strehl_pred"].append(round(strehl_pred, 4))
            out["rms_open_nm"].append(round(rms_open * lam / (2 * np.pi) * 1e9, 2))
            out["rms_closed_nm"].append(round(rms_closed * lam / (2 * np.pi) * 1e9, 2))
            out["frames"].append({
                "incoming": _downsample(phase_masked),
                "residual": _downsample(residual_rad),
                "dm_um": dm_um,
                "spot_image": _pack_spot_image(self.sensor, sx, sy),
            })

        out["mean_strehl_open"] = round(float(np.mean(out["strehl_open"])), 4)
        out["mean_strehl_closed"] = round(float(np.mean(out["strehl_closed"])), 4)
        out["mean_strehl_pred"] = round(float(np.mean(out["strehl_pred"])), 4)
        out["n_actuators"] = self.dm.n_actuators
        out["act_x"] = np.round(self.dm.act_x, 4).tolist()
        out["act_y"] = np.round(self.dm.act_y, 4).tolist()
        out["stroke_limit_um"] = self.dm.stroke_limit_um
        return out

    @staticmethod
    def _fit_ar1(seq: np.ndarray) -> np.ndarray:
        X, Y = seq[:-1], seq[1:]
        num = np.sum(X * Y, axis=0)
        den = np.sum(X * X, axis=0)
        a = np.where(den > 1e-12, num / den, 0.0)
        return np.clip(a, -0.999, 0.999)

    @staticmethod
    def _rms_rad(phase_rad: np.ndarray, mask: np.ndarray) -> float:
        v = phase_rad[mask]
        return float(np.sqrt(np.mean((v - v.mean()) ** 2)))

    # ------------------------------------------------------------------
    # Turbulence parameters (r0 / tau0)
    # ------------------------------------------------------------------

    def estimate(self, source_id: str) -> dict:
        self.ensure()
        src = self.source(source_id)
        from temporal.turbulence_param import TurbulenceParameterEstimator
        s = src["config"]["sim"]
        est = TurbulenceParameterEstimator(
            wavelength=s["wavelength_m"], D=s["aperture_diameter_m"],
            dt=s["dt_s"], n_subapertures=s["n_subapertures"],
        )
        p = est.fit(src["zernike_true"])
        return {k: (float(v) if np.isscalar(v) else v) for k, v in p.items()
                if isinstance(v, (int, float, np.floating, np.integer))}

    # ------------------------------------------------------------------
    # Real BMP ingestion (shared by upload + synthetic-sample endpoints)
    # ------------------------------------------------------------------

    def process_real(self, bmp_dir: str, reference: str | None = None, n_show: int = 4) -> dict:
        self.ensure()
        from data.load_real_frames import RealSHWFSLoader
        from temporal.turbulence_param import TurbulenceParameterEstimator

        cfg = merged_config(None)
        s = cfg["sim"]
        loader = RealSHWFSLoader(cfg, bmp_dir=bmp_dir, reference_frame_path=reference)
        sx, sy = loader.process_all(verbose=False)
        coeffs = self.mod.reconstruct_batch(sx, sy)
        phases = np.tensordot(coeffs, self.basis, axes=(1, 0))
        phase_m = phases * (s["wavelength_m"] / (2 * np.pi))
        _, cmds_um = self.dm.commands_batch(phase_m, self.dm.mask)
        params = TurbulenceParameterEstimator(
            s["wavelength_m"], s["aperture_diameter_m"], s["dt_s"], s["n_subapertures"],
        ).fit(coeffs)
        n = min(n_show, phases.shape[0])
        return {
            "n_frames": int(phases.shape[0]),
            "phase_maps": [_downsample(phases[i]) for i in range(n)],
            "actuator_um": [np.round(cmds_um[i], 3).tolist() for i in range(n)],
            "act_x": np.round(self.dm.act_x, 4).tolist(),
            "act_y": np.round(self.dm.act_y, 4).tolist(),
            "stroke_limit_um": self.dm.stroke_limit_um,
            "r0_m": float(params["r0_m"]),
            "tau0_s": float(params["tau0_s"]),
            "wind_speed_ms": float(params["wind_speed_ms"]),
        }

    @property
    def synthetic_bmp_dir(self) -> str:
        return str(ROOT / merged_config(None)["paths"]["data_dir"] / "synthetic_bmp")

    # ------------------------------------------------------------------
    # SLODAR Cn2(h)
    # ------------------------------------------------------------------

    def slodar(self, overrides: dict, n_frames: int = 40, seed: int = 11) -> dict:
        self.ensure()
        from sim.turbulence import build_atmosphere_from_config
        from profiling.slodar import SLODARProfiler, simulate_dual_star_slopes, validate_slodar

        cfg = merged_config(overrides)
        s = cfg["sim"]
        N = s["grid_size"]
        pixel_scale = s["aperture_diameter_m"] / N
        star_sep_rad = np.deg2rad(cfg["slodar"]["star_separation_arcsec"] / 3600.0)
        atmosphere = build_atmosphere_from_config(cfg, N=N, pixel_scale=pixel_scale, seed=seed)
        s1, s2 = simulate_dual_star_slopes(atmosphere, self.sensor, star_sep_rad, n_frames=n_frames)
        profiler = SLODARProfiler(
            n_subapertures=s["n_subapertures"], subaperture_pitch_m=s["mla_pitch_m"],
            star_separation_rad=star_sep_rad,
            max_altitude_m=max(cfg["turbulence"]["layer_altitudes_m"]) * 1.2,
            n_bins=cfg["slodar"]["n_altitude_bins"],
        )
        cn2 = profiler.run(s1, s2)
        altitudes, cn2_norm = profiler.fit_profile(cn2, profiler.altitude_bins)
        val = validate_slodar(cn2_norm, np.array(cfg["turbulence"]["layer_cn2_weights"]),
                              np.array(cfg["turbulence"]["layer_altitudes_m"], dtype=float))
        return {
            "altitudes_m": [float(a) for a in altitudes],
            "cn2": [float(c) for c in cn2_norm],
            "true_altitudes_m": list(cfg["turbulence"]["layer_altitudes_m"]),
            "true_cn2": list(cfg["turbulence"]["layer_cn2_weights"]),
            "l2_error": float(val["l2_error"]),
            "recovered_layer_altitudes": [float(a) for a in val["recovered_layer_altitudes"]],
        }


_ENGINE = Engine()


def get_engine() -> Engine:
    return _ENGINE.ensure()
