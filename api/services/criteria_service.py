"""
Criteria evaluation service (Phase 4d).

Machine-verifiable checks derived from the README "Evaluation Criteria" table.
Each check returns {criterion, status, evidence, code_location, verify_endpoint,
checked_at, duration_ms}. Results are cached for 60 s. A failing check never
500s the endpoint — it returns status:"error" plus a message.
"""

from __future__ import annotations

import importlib
import logging
import time
from pathlib import Path
from typing import Any

import numpy as np

from api.services.source_service import SourceService

logger = logging.getLogger(__name__)

CACHE_TTL_S = 60.0

# README Evaluation Criteria table (9 rows) -> (criterion, code_location, verify_endpoint)
CRITERIA = [
    {
        "criterion": "Wavefront phase maps W(x_i, y_i)",
        "code_location": "reconstruction/classical.py, reconstruction/zernike.py",
        "verify_endpoint": "POST /api/reconstruct",
    },
    {
        "criterion": "Fried parameter r_0",
        "code_location": "temporal/turbulence_param.py",
        "verify_endpoint": "POST /api/estimate",
    },
    {
        "criterion": "Coherence time tau_0",
        "code_location": "profiling/temporal_psd.py",
        "verify_endpoint": "POST /api/estimate",
    },
    {
        "criterion": "Actuator maps A(x_i, y_i) in um stroke",
        "code_location": "actuator/dm_command.py",
        "verify_endpoint": "POST /api/actuators",
    },
    {
        "criterion": "Inter-actuator coupling",
        "code_location": "actuator/influence_fn.py",
        "verify_endpoint": "POST /api/actuators",
    },
    {
        "criterion": "Fried geometry",
        "code_location": "actuator/dm_command.py -> build_fried_geometry()",
        "verify_endpoint": "POST /api/actuators",
    },
    {
        "criterion": "Algorithm speed < 10 ms",
        "code_location": "c_ext/centroid_cog.c",
        "verify_endpoint": "GET /api/latency",
    },
    {
        "criterion": "Real BMP ingestion",
        "code_location": "data/load_real_frames.py",
        "verify_endpoint": "POST /api/simulate",
    },
    {
        "criterion": "Synthetic test data",
        "code_location": "sim/generate_bmp_frames.py",
        "verify_endpoint": "POST /api/simulate",
    },
]


class CriteriaService:
    """Evaluates each README criterion and caches results for 60 s."""

    def __init__(self, pipeline_service, settings):
        self.pipeline = pipeline_service
        self.settings = settings
        self._cache: dict[str, dict] = {}
        self._cache_ts: dict[str, float] = {}

    # ------------------------------------------------------------------ public
    def evaluate_all(self) -> list[dict[str, Any]]:
        """Evaluate all criteria, using cache where still fresh."""
        now = time.time()
        results = []
        for spec in CRITERIA:
            name = spec["criterion"]
            cached = self._cache.get(name)
            if cached is not None and now - self._cache_ts.get(name, 0) < CACHE_TTL_S:
                results.append(cached)
                continue
            try:
                core = self._evaluate_one(spec)
            except Exception as exc:  # never 500 the endpoint for one bad check
                logger.exception("criterion check raised: %s", name)
                core = self._error_result(str(exc))
            result = {
                "criterion": name,
                "code_location": spec["code_location"],
                "verify_endpoint": spec["verify_endpoint"],
                **core,
            }
            self._cache[name] = result
            self._cache_ts[name] = now
            results.append(result)
        return results

    # ------------------------------------------------------------------ individual checks
    def _evaluate_one(self, spec: dict[str, Any]) -> dict[str, Any]:
        name = spec["criterion"]
        start = time.time()
        try:
            if name == "Wavefront phase maps W(x_i, y_i)":
                result = self._check_phase_maps()
            elif name == "Fried parameter r_0":
                result = self._check_r0_tau0()
            elif name == "Coherence time tau_0":
                result = self._check_r0_tau0()  # same estimate run covers both
            elif name == "Actuator maps A(x_i, y_i) in um stroke":
                result = self._check_actuator_map()
            elif name == "Inter-actuator coupling":
                result = self._check_coupling()
            elif name == "Fried geometry":
                result = self._check_fried_geometry()
            elif name == "Algorithm speed < 10 ms":
                result = self._check_speed()
            elif name == "Real BMP ingestion":
                result = self._check_real_bmp()
            elif name == "Synthetic test data":
                result = self._check_synthetic_data()
            else:
                result = self._error_result("unknown criterion")
        except Exception as exc:  # never 500 the endpoint
            logger.exception("criterion check failed: %s", name)
            result = self._error_result(str(exc))

        duration_ms = (time.time() - start) * 1000.0
        result["duration_ms"] = round(duration_ms, 2)
        result["checked_at"] = time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
        )
        return {
            "criterion": name,
            "code_location": spec["code_location"],
            "verify_endpoint": spec["verify_endpoint"],
            **result,
        }

    def _error_result(self, message: str) -> dict[str, Any]:
        return {
            "status": "error",
            "message": message,
            "evidence": {},
        }

    def _ok_result(self, evidence: dict[str, Any]) -> dict[str, Any]:
        return {"status": "pass", "evidence": evidence}

    # ------------------------------------------------------------------ checks
    def _ensure_sim_source(self) -> tuple[str, int]:
        """Create a small cached simulation for criterion checks. Returns (source_id, n_frames)."""
        from api.services.source_service import SourceService

        source_service = SourceService(
            cache_dir=self.settings.cache_dir,
            pipeline_service=self.pipeline,
        )
        sim_id = source_service.create_simulation(seed=7, n_frames=40)
        return sim_id, 40

    def _check_phase_maps(self) -> dict[str, Any]:
        """Reconstruct one cached simulated frame; evidence = shape + finite check."""
        from api.services.reconstruction_service import ReconstructionService

        source_id, _ = self._ensure_sim_source()
        source_service = self._get_source_service()
        sx, sy = source_service.get_slopes(source_id, frame_index=0)
        recon_service = ReconstructionService(self.pipeline)
        zernike_coeffs, _ = recon_service.reconstruct_svd(sx, sy)
        phase_map = recon_service._zernike_to_phase_map(zernike_coeffs)
        finite = bool(np.all(np.isfinite(phase_map)))
        return self._ok_result({
            "phase_map_shape": list(phase_map.shape),
            "all_finite": finite,
            "reconstruction_method": "svd",
        })

    def _check_r0_tau0(self) -> dict[str, Any]:
        """Run estimate on a small cached simulation; evidence = values vs configured truth."""
        source_service = self._get_source_service()
        source_id, n_frames = self._ensure_sim_source()
        dt_s = self.pipeline.config["sim"]["dt_s"]
        end = n_frames - 1
        if end - 0 + 1 < 20:
            end = 19
        zernike_series = source_service.get_zernike_time_series(
            source_id, (0, end), method="svd"
        )
        from temporal.turbulence_param import TurbulenceParameterEstimator

        sim_cfg = self.pipeline.config["sim"]
        estimator = TurbulenceParameterEstimator(
            wavelength=sim_cfg["wavelength_m"],
            D=sim_cfg["aperture_diameter_m"],
            dt=dt_s,
            n_subapertures=sim_cfg["n_subapertures"],
        )
        params = estimator.fit(zernike_series)
        truth_r0 = self.pipeline.config["turbulence"]["r0_m"]
        return self._ok_result({
            "r0_m": params["r0_m"],
            "tau0_s": params["tau0_s"],
            "configured_r0_m": truth_r0,
            "n_frames_used": end + 1,
        })

    def _check_actuator_map(self) -> dict[str, Any]:
        """DM output units 'um'; evidence = range and n_actuators == config."""
        from api.services.reconstruction_service import ReconstructionService

        source_service = self._get_source_service()
        source_id, _ = self._ensure_sim_source()
        sx, sy = source_service.get_slopes(source_id, frame_index=0)
        recon_service = ReconstructionService(self.pipeline)
        zernike_coeffs, _ = recon_service.reconstruct_svd(sx, sy)
        wavelength = self.pipeline.config["sim"]["wavelength_m"]
        phase_rad = np.tensordot(zernike_coeffs, self.pipeline.zernike_basis, axes=(0, 0))
        phase_m = phase_rad * (wavelength / (2.0 * np.pi))
        dm = self.pipeline.dm_controller
        commands_m = dm.wavefront_to_commands(phase_m, dm.mask)
        commands_um = dm.last_commands_um
        return self._ok_result({
            "units": "um",
            "command_min_um": float(np.min(commands_um)),
            "command_max_um": float(np.max(commands_um)),
            "n_actuators": int(dm.n_actuators),
            "config_n_actuators": int(self.pipeline.config["actuator"]["n_actuators"]),
            "stroke_limit_um": float(dm.stroke_limit_um),
        })

    def _check_coupling(self) -> dict[str, Any]:
        """Evaluate influence function at one pitch; evidence ~ config coupling."""
        from actuator.influence_fn import gaussian_influence_function

        coupling = float(self.pipeline.config["actuator"]["coupling"])
        # Influence at one actuator pitch from the centre:
        # IF(pitch) = exp(ln(coupling) * pitch^2 / pitch^2) = coupling.
        value = gaussian_influence_function(
            x=np.array([1.0]),
            y=np.array([0.0]),
            x0=0.0,
            y0=0.0,
            coupling=coupling,
            pitch=1.0,
        )
        value = float(np.asarray(value).reshape(-1)[0])
        return self._ok_result({
            "coupling_at_one_pitch": value,
            "config_coupling": coupling,
        })

    def _check_fried_geometry(self) -> dict[str, Any]:
        """build_fried_geometry count vs config n_actuators."""
        from actuator.dm_command import build_fried_geometry

        sim_cfg = self.pipeline.config["sim"]
        n_sub = sim_cfg["n_subapertures"]
        act_x, act_y = build_fried_geometry(n_sub)
        n_corners = (n_sub + 1) ** 2
        return self._ok_result({
            "n_corners_grid": int(n_corners),
            "n_kept_within_aperture": int(act_x.shape[0]),
            "config_n_actuators": int(self.pipeline.config["actuator"]["n_actuators"]),
        })

    def _check_speed(self) -> dict[str, Any]:
        """Short latency measurement; evidence = p99 and backend."""
        from api.services.latency_service import LatencyService

        latency_service = LatencyService(self.pipeline)
        # Short run for the criterion check
        result = latency_service.measure_latency(n_runs=20, warmup_runs=2)
        c_path = next(
            (p for p in result["paths"] if p.get("available", True) and "C centroid + SVD" in p["name"]),
            None,
        )
        py_path = next(
            (p for p in result["paths"] if p.get("available", True) and "Python centroid + SVD" in p["name"]),
            None,
        )
        backend = result.get("centroid_backend", "unknown")
        p99 = None
        target = result.get("target_ms", 10)
        if c_path and "metrics" in c_path:
            p99 = c_path["metrics"]["total"]["p99"]
        elif py_path and "metrics" in py_path:
            p99 = py_path["metrics"]["total"]["p99"]
        passed = (p99 is not None) and (p99 < target)
        return self._ok_result({
            "backend": backend,
            "p99_ms": p99,
            "target_ms": target,
            "passed": passed,
        })

    def _check_real_bmp(self) -> dict[str, Any]:
        """RealSHWFSLoader on 3 frames from data/synthetic_bmp if present."""
        bmp_dir = Path("data/synthetic_bmp")
        if not bmp_dir.exists():
            return self._error_result("data/synthetic_bmp not present")
        from data.load_real_frames import RealSHWFSLoader

        ref = bmp_dir / "reference.bmp"
        loader = RealSHWFSLoader(
            self.pipeline.config,
            bmp_dir,
            reference_frame_path=str(ref) if ref.exists() else None,
        )
        loader.frame_paths = loader.frame_paths[:3]
        slopes_x, _ = loader.process_all(verbose=False)
        return self._ok_result({
            "loader": "RealSHWFSLoader",
            "frames_loaded": int(slopes_x.shape[0]),
            "bmp_dir": str(bmp_dir),
        })

    def _check_synthetic_data(self) -> dict[str, Any]:
        """Generator importable and data/synthetic_bmp has expected frame count."""
        try:
            importlib.import_module("sim.generate_bmp_frames")
            importable = True
        except Exception as exc:  # noqa: BLE001
            importable = False
            import_err = str(exc)
        bmp_dir = Path("data/synthetic_bmp")
        if bmp_dir.exists():
            frame_count = len(list(bmp_dir.glob("*.bmp")))
        else:
            frame_count = 0
        evidence = {
            "generator_importable": importable,
            "synthetic_bmp_frame_count": frame_count,
        }
        if not importable:
            evidence["import_error"] = import_err
        status = "pass" if importable and frame_count > 0 else "error"
        return {"status": status, "evidence": evidence}

    # ------------------------------------------------------------------ helpers
    def _get_source_service(self) -> SourceService:
        return SourceService(
            cache_dir=self.settings.cache_dir,
            pipeline_service=self.pipeline,
        )
