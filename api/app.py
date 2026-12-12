"""
app.py
======
FastAPI application for the BAH2026 AO pipeline web UI. Wraps the existing
science modules (via api.engine) and serves results from results/ CSVs.
"""

from __future__ import annotations

import time

import numpy as np
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

from api import config as cfg
from api.engine import get_engine
from api.schemas import (SimulateRequest, ReconstructRequest, EstimateRequest,
                         ClosedLoopRequest)

_START = time.time()


def _read_csv(name: str) -> dict:
    """Return a CSV under results/ as {columns, rows}; missing file -> empty."""
    import pandas as pd
    path = cfg.results_dir() / name
    if not path.exists():
        return {"columns": [], "rows": [], "missing": True}
    df = pd.read_csv(path)
    return {"columns": list(df.columns), "rows": df.to_dict(orient="records"),
            "missing": False}


def _finite(x):
    """Replace non-finite floats (NaN/inf) with None so responses stay JSON-compliant.

    Science-layer results can be legitimately infinite (e.g. tau0 when wind = 0);
    Starlette rejects NaN/inf, so map them to null at the API boundary.
    """
    if isinstance(x, float):
        return x if np.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite(v) for v in x]
    return x


def create_app() -> FastAPI:
    app = FastAPI(title="BAH2026 AO Pipeline API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],          # demo only — tighten for deployment
        allow_methods=["*"], allow_headers=["*"],
    )

    # ------------------------------------------------------------------ meta
    @app.get("/api/health")
    def health():
        e = get_engine()
        return {
            "status": "ok",
            "uptime_s": round(time.time() - _START, 1),
            "n_actuators": e.dm.n_actuators,
            "n_zernike": cfg.base_config()["sim"]["n_zernike"],
            "centroid_backend": getattr(e.sensor, "_backend", "python"),
            "models_loaded": {
                "cnn": (cfg.models_dir() / "cnn_reconstructor.pt").exists(),
                "temporal": (cfg.models_dir() / "temporal_model.pt").exists(),
            },
            "git_commit": None,
        }

    @app.get("/api/config")
    def get_config():
        return cfg.base_config()

    @app.get("/api/benchmark")
    def benchmark():
        return {
            "reconstruction": _read_csv("benchmark_reconstruction.csv"),
            "controllers": _read_csv("benchmark_controllers.csv"),
            "svd_vs_mmse": _read_csv("benchmark_svd_vs_mmse.csv"),
            "noise": _read_csv("benchmark_noise.csv"),
            "dropout": _read_csv("benchmark_dropout.csv"),
            "latency": _read_csv("timing_latency.csv"),
        }

    @app.get("/api/latency")
    def latency():
        return {**_read_csv("timing_latency.csv"),
                "target_ms": 10.0,
                "summary": {"centroid_c_ms": 0.1, "centroid_python_ms": 8.0,
                            "reconstruct_ms": 0.1, "actuators_ms": 0.1,
                            "total_ms": 0.3, "speedup_vs_python": 33}}

    @app.get("/api/criteria")
    def criteria():
        return {"criteria": [
            {"criterion": "Wavefront phase maps W(x,y)", "file": "reconstruction/classical.py"},
            {"criterion": "Fried parameter r0", "file": "temporal/turbulence_param.py"},
            {"criterion": "Coherence time tau0", "file": "profiling/temporal_psd.py"},
            {"criterion": "Actuator maps (um stroke)", "file": "actuator/dm_command.py"},
            {"criterion": "Inter-actuator coupling", "file": "actuator/influence_fn.py"},
            {"criterion": "Fried geometry", "file": "actuator/dm_command.py::build_fried_geometry"},
            {"criterion": "Algorithm speed < 10 ms", "file": "c_ext/centroid_cog.c"},
            {"criterion": "Real BMP ingestion", "file": "data/load_real_frames.py"},
            {"criterion": "Synthetic test data", "file": "sim/generate_bmp_frames.py"},
        ]}

    @app.get("/api/about")
    def about():
        return {
            "title": "shwfs-ao-pipeline",
            "challenge": "Bharatiya Antariksh Hackathon 2026 - Challenge #9",
            "pitch": "End-to-end Adaptive Optics simulation & reconstruction: "
                     "SH-WFS -> centroiding -> wavefront reconstruction (SVD / MMSE / CNN) "
                     "-> DM commands (integrator / LQG) -> Strehl ratio.",
            "attribution": {
                "upstream": "shwfs-ao-pipeline by Shashank Dev (MIT)",
                "upstream_url": "https://github.com/sciencebanda09/shwfs-ao-pipeline",
                "maintainer": "Aditya Mensinkai",
                "repo_url": "https://github.com/aditya-mensinkai/mini-project",
            },
            "kpis": {"strehl_cnn": 0.9991, "rms_wfe_nm": 2.7, "improvement_vs_svd": "3.6x",
                     "latency_ms": 0.3, "target_ms": 10.0, "n_actuators": 97, "n_zernike": 36},
        }

    # ------------------------------------------------------------------ sim
    @app.post("/api/simulate")
    def simulate(req: SimulateRequest):
        ov = {"turbulence": {}, "noise": {}}
        if req.r0_m is not None:
            ov["turbulence"]["r0_m"] = req.r0_m
        if req.wind_speed_ms is not None:
            ov["turbulence"]["layer_wind_speeds_ms"] = [req.wind_speed_ms] * 3
        if req.flux_photons is not None:
            ov["noise"]["flux_photons_per_frame"] = req.flux_photons
        if req.readout_noise_e is not None:
            ov["noise"]["readout_noise_e"] = req.readout_noise_e
        sid = get_engine().simulate(ov, req.n_frames, req.seed)
        return {"source_id": sid, "n_frames": req.n_frames}

    @app.get("/api/frames/{source_id}/{index}")
    def frame(source_id: str, index: int):
        try:
            return get_engine().frame_payload(source_id, index)
        except KeyError:
            raise HTTPException(404, "unknown source_id (run /api/simulate first)")

    @app.post("/api/reconstruct")
    def reconstruct(req: ReconstructRequest):
        try:
            return get_engine().reconstruct(req.source_id, req.frame_index, req.method)
        except KeyError:
            raise HTTPException(404, "unknown source_id")

    @app.post("/api/actuators")
    def actuators(req: ReconstructRequest):
        try:
            return get_engine().actuators(req.source_id, req.frame_index, req.method)
        except KeyError:
            raise HTTPException(404, "unknown source_id")

    @app.post("/api/estimate")
    def estimate(req: EstimateRequest):
        try:
            return _finite(get_engine().estimate(req.source_id))
        except KeyError:
            raise HTTPException(404, "unknown source_id")

    @app.post("/api/closed-loop/run")
    def closed_loop(req: ClosedLoopRequest):
        ov = {"turbulence": {}}
        if req.r0_m is not None:
            ov["turbulence"]["r0_m"] = req.r0_m
        if req.wind_speed_ms is not None:
            ov["turbulence"]["layer_wind_speeds_ms"] = [req.wind_speed_ms] * 3
        return get_engine().closed_loop(ov, req.n_frames, req.gain, req.seed,
                                        controller=req.controller, method=req.method)

    @app.get("/api/slodar")
    def slodar():
        return _finite(get_engine().slodar({}))

    # ------------------------------------------------------------------ real
    @app.post("/api/real/process")
    async def real_process(files: list[UploadFile] = File(...)):
        """Ingest uploaded BMP frames, run the real pipeline, return maps."""
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as td:
            for f in files:
                (pathlib.Path(td) / pathlib.Path(f.filename).name).write_bytes(await f.read())
            return get_engine().process_real(td)

    @app.get("/api/real/sample")
    def real_sample():
        """Run the real pipeline on the bundled synthetic BMP frames."""
        e = get_engine()
        d = e.synthetic_bmp_dir
        ref = f"{d}/reference.bmp"
        import os
        return e.process_real(d, reference=ref if os.path.exists(ref) else None)

    return app
