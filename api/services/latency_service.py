"""
Latency measurement service for Phase 3.
"""

import logging
import time
import gc
import platform
import subprocess
from typing import Optional

import numpy as np
import torch

logger = logging.getLogger(__name__)


class LatencyService:
    """Service for measuring pipeline latency."""

    def __init__(self, pipeline_service):
        self.pipeline = pipeline_service
        self.config = pipeline_service.config

    def _get_cpu_model(self) -> str:
        """Get CPU model string."""
        try:
            if platform.system() == "Darwin":  # macOS
                result = subprocess.run(
                    ["sysctl", "-n", "machdep.cpu.brand_string"],
                    capture_output=True,
                    text=True,
                    timeout=1
                )
                return result.stdout.strip() if result.returncode == 0 else "unknown"
            elif platform.system() == "Linux":
                with open("/proc/cpuinfo", "r") as f:
                    for line in f:
                        if "model name" in line:
                            return line.split(":")[1].strip()
            return "unknown"
        except Exception:
            return "unknown"

    def _get_cpu_cores(self) -> int:
        """Get number of CPU cores."""
        try:
            import os
            return os.cpu_count() or 1
        except Exception:
            return 1

    def _generate_test_frames(self, n_frames: int = 50):
        """Generate test sensor slopes for latency measurement."""
        from sim.turbulence import build_atmosphere_from_config
        from sim.shwfs import SHWFSSensor
        from sim.phase_screen import apply_aperture_mask

        sim_cfg = self.config["sim"]

        # Create atmosphere from config
        atmosphere = build_atmosphere_from_config(
            self.config,
            N=sim_cfg["grid_size"],
            pixel_scale=sim_cfg["aperture_diameter_m"] / sim_cfg["grid_size"],
            seed=12345
        )

        sensor = SHWFSSensor(
            n_subapertures=sim_cfg["n_subapertures"],
            pixels_per_subaperture=sim_cfg["detector_pixels_per_subaperture"],
            focal_length=sim_cfg["focal_length_m"],
            pitch=sim_cfg["mla_pitch_m"],
            wavelength=sim_cfg["wavelength_m"],
        )

        slopes_x_frames = []
        slopes_y_frames = []

        for _ in range(n_frames):
            atmosphere.evolve(sim_cfg["dt_s"])
            phase = atmosphere.get_integrated_phase_radians()
            phase_masked = apply_aperture_mask(phase, "circular")
            sx, sy = sensor.propagate(phase_masked)
            slopes_x_frames.append(sx)
            slopes_y_frames.append(sy)

        return np.array(slopes_x_frames), np.array(slopes_y_frames), sensor

    def _generate_spot_frames(
        self, sensor, slopes_x_frames, slopes_y_frames, max_frames: int = 10
    ) -> list[np.ndarray]:
        """Render a few full detector frames used to time centroiding."""
        from sim.generate_bmp_frames import slopes_to_wfs_frame

        noise_cfg = self.config.get("noise", {})
        rng = np.random.default_rng(12345)
        n = min(max_frames, len(slopes_x_frames))
        frames = []
        for k in range(n):
            frame = slopes_to_wfs_frame(
                sensor,
                slopes_x_frames[k],
                slopes_y_frames[k],
                flux_photons=noise_cfg.get("flux_photons_per_frame", 1000.0),
                readout_noise_e=noise_cfg.get("readout_noise_e", 3.0),
                rng=rng,
            )
            frames.append(frame.astype(np.float32, copy=False))
        return frames

    def _centroid_frame(self, frame: np.ndarray, sensor, use_c: bool) -> None:
        """Run one centroiding pass over a detector frame."""
        from sim.noise import centroid_cog

        n_sub = sensor.n_sub
        pps = sensor.pix_per_sub
        valid = sensor.valid_mask

        if use_c and self.pipeline.centroid_backend == "c_ext":
            import centroid_cog as c_ext

            c_ext.cog_batch(frame.tobytes(), n_sub, pps, 3.0)
            return

        for i in range(n_sub):
            for j in range(n_sub):
                if not valid[i, j]:
                    continue
                tile = frame[i * pps:(i + 1) * pps, j * pps:(j + 1) * pps]
                centroid_cog(tile)

    def measure_latency(
        self,
        n_runs: int = 200,
        warmup_runs: int = 10
    ) -> dict:
        """
        Measure end-to-end latency for three paths:
        1. C centroid + SVD recon
        2. Python centroid + SVD recon
        3. C centroid + CNN recon
        """
        # Generate test frames
        logger.info(f"Generating {50} test frames for latency measurement")
        slopes_x_frames, slopes_y_frames, sensor = self._generate_test_frames(50)
        spot_frames = self._generate_spot_frames(sensor, slopes_x_frames, slopes_y_frames)

        results = {
            "paths": [],
            "hardware": {
                "cpu_model": self._get_cpu_model(),
                "cores": self._get_cpu_cores(),
                "os": platform.system(),
                "python_version": platform.python_version(),
                "numpy_version": np.__version__,
                "torch_version": torch.__version__,
                "torch_device": str(self.pipeline.device),
                "torch_threads": torch.get_num_threads(),
            },
            "scope": "pipeline compute only, excludes HTTP and serialisation",
            "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "target_ms": 10,
            "centroid_backend": self.pipeline.centroid_backend,
        }

        # Path 1: C centroid + SVD (or Python if C unavailable)
        centroid_backend = self.pipeline.centroid_backend
        if centroid_backend == "c_ext":
            path1_result = self._measure_path_c_svd(
                slopes_x_frames, slopes_y_frames, n_runs, warmup_runs, sensor, spot_frames
            )
            results["paths"].append(path1_result)

        # Path 2: Python centroid + SVD (always measure for comparison)
        path2_result = self._measure_path_python_svd(
            slopes_x_frames, slopes_y_frames, n_runs, warmup_runs, sensor, spot_frames
        )
        results["paths"].append(path2_result)

        # Path 3: C centroid + CNN (if available)
        if self.pipeline.has_cnn() and centroid_backend == "c_ext":
            path3_result = self._measure_path_c_cnn(
                slopes_x_frames, slopes_y_frames, n_runs, warmup_runs, sensor, spot_frames
            )
            results["paths"].append(path3_result)
        elif not self.pipeline.has_cnn():
            results["paths"].append({
                "name": "C centroid + CNN recon",
                "available": False,
                "reason": "CNN checkpoint not loaded"
            })
        else:
            results["paths"].append({
                "name": "C centroid + CNN recon",
                "available": False,
                "reason": "C extension not available"
            })

        # Compute speedup if both C and Python are available
        if centroid_backend == "c_ext" and len(results["paths"]) >= 2:
            c_path = next(p for p in results["paths"] if p.get("available", True) and "C centroid + SVD" in p["name"])
            py_path = next(p for p in results["paths"] if p.get("available", True) and "Python centroid + SVD" in p["name"])
            if "metrics" in c_path and "metrics" in py_path:
                c_centroid_ms = c_path["metrics"]["centroiding"]["mean"]
                py_centroid_ms = py_path["metrics"]["centroiding"]["mean"]
                results["speedup_c_vs_python"] = py_centroid_ms / c_centroid_ms if c_centroid_ms > 0 else 1.0

        return results

    def _measure_path_c_svd(self, slopes_x, slopes_y, n_runs, warmup, sensor, spot_frames):
        """Measure C centroid + SVD path."""
        return self._measure_pipeline_path(
            "C centroid + SVD recon", slopes_x, slopes_y, n_runs, warmup,
            use_cnn=False, use_c=True, sensor=sensor, spot_frames=spot_frames,
        )

    def _measure_path_python_svd(self, slopes_x, slopes_y, n_runs, warmup, sensor, spot_frames):
        """Measure Python centroid + SVD path."""
        return self._measure_pipeline_path(
            "Python centroid + SVD recon", slopes_x, slopes_y, n_runs, warmup,
            use_cnn=False, use_c=False, sensor=sensor, spot_frames=spot_frames,
        )

    def _measure_path_c_cnn(self, slopes_x, slopes_y, n_runs, warmup, sensor, spot_frames):
        """Measure C centroid + CNN path."""
        return self._measure_pipeline_path(
            "C centroid + CNN recon", slopes_x, slopes_y, n_runs, warmup,
            use_cnn=True, use_c=True, sensor=sensor, spot_frames=spot_frames,
        )

    def _measure_pipeline_path(
        self, name, slopes_x, slopes_y, n_runs, warmup,
        use_cnn, use_c, sensor, spot_frames,
    ):
        """Measure centroiding + reconstruction latency for one path."""
        from api.services.reconstruction_service import ReconstructionService

        recon_service = ReconstructionService(self.pipeline)
        n_frames = len(slopes_x)

        def run_once(frame_idx):
            if use_cnn:
                _, _ = recon_service.reconstruct_cnn(slopes_x[frame_idx], slopes_y[frame_idx])
            else:
                _, _ = recon_service.reconstruct_svd(slopes_x[frame_idx], slopes_y[frame_idx])

        def centroid_once(frame_idx):
            self._centroid_frame(spot_frames[frame_idx % len(spot_frames)], sensor, use_c=use_c)

        # Warmup (centroid + reconstruction, same order as the measured loop)
        for i in range(warmup):
            frame_idx = i % n_frames
            centroid_once(frame_idx)
            run_once(frame_idx)

        # Disable GC during measurement
        gc_was_enabled = gc.isenabled()
        gc.disable()

        try:
            centroid_times = []
            reconstruction_times = []
            total_times = []

            for i in range(n_runs):
                frame_idx = i % n_frames

                t_start = time.perf_counter_ns()
                centroid_once(frame_idx)
                t_mid = time.perf_counter_ns()
                run_once(frame_idx)
                t_end = time.perf_counter_ns()

                centroid_times.append((t_mid - t_start) / 1e6)
                reconstruction_times.append((t_end - t_mid) / 1e6)
                total_times.append((t_end - t_start) / 1e6)

        finally:
            if gc_was_enabled:
                gc.enable()

        # Compute statistics
        centroid_times_arr = np.array(centroid_times)
        recon_times_arr = np.array(reconstruction_times)
        total_times_arr = np.array(total_times)

        return {
            "name": name,
            "available": True,
            "metrics": {
                "centroiding": self._compute_stats(centroid_times_arr, n_runs),
                "reconstruction": self._compute_stats(recon_times_arr, n_runs),
                "total": self._compute_stats(total_times_arr, n_runs),
            },
            "meets_target": bool(np.percentile(total_times_arr, 99) < 10.0)
        }

    def _compute_stats(self, times_ms: np.ndarray, n: int) -> dict:
        """Compute statistics for timing measurements."""
        return {
            "mean": float(np.mean(times_ms)),
            "p50": float(np.percentile(times_ms, 50)),
            "p95": float(np.percentile(times_ms, 95)),
            "p99": float(np.percentile(times_ms, 99)),
            "max": float(np.max(times_ms)),
            "n": n
        }
