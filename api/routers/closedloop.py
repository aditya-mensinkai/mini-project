"""
Closed-loop endpoints (Phase 4/5).

POST /api/closed-loop/run   - run compare_controllers() on a fresh seeded
                              atmosphere and return per-controller time series.
WS  /ws/closed-loop         - playback streaming of a closed-loop run result.

Closed-loop here is *playback*: compare_controllers() runs once on a shared
atmosphere (deterministic given a seed), and results are streamed frame by
frame over the WebSocket. No per-step API modification is needed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect, Query

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory store of completed closed-loop runs keyed by run id (playback cache).
_closedloop_runs: dict[str, dict] = {}
# Lock serializing closed-loop compute so it doesn't contend with latency.
_compute_lock = asyncio.Lock()


def _get_pipeline(request: Request):
    return request.app.state.pipeline_service


@router.post("/closed-loop/run")
async def closed_loop_run(request: Request) -> dict[str, Any]:
    """
    Run a closed-loop comparison on a freshly generated seeded atmosphere.

    Body (all optional):
      seed: int            - random seed (default 7)
      n_frames: int        - number of frames (default 200)
      controllers: list    - subset of [integrator, lqg, lqg_predictive]

    Returns run_id plus per-controller strehl[] and rms_wfe_nm[] time series
    (downsampled residuals). The full series are cached for WS playback.
    """
    body = await request.json()
    seed = int(body.get("seed", 7))
    n_frames = int(body.get("n_frames", 200))
    controllers = body.get("controllers") or ["integrator", "lqg", "lqg_predictive"]

    pipeline = _get_pipeline(request)
    sim_cfg = pipeline.config["sim"]
    recon_cfg = pipeline.config["reconstruction"]

    async with _compute_lock:
        # Build a shared atmosphere so all controllers see identical turbulence.
        from sim.turbulence import build_atmosphere_from_config
        from sim.shwfs import SHWFSSensor
        from sim.phase_screen import (
            apply_aperture_mask,
            get_aperture_mask,
            compute_rms_wavefront_error,
            compute_strehl_ratio,
        )
        from reconstruction.zernike import zernike_basis
        from reconstruction.classical import ModalReconstructor
        from actuator.dm_command import DMController
        import numpy as np

        N = sim_cfg["grid_size"]
        pixel_scale = sim_cfg["aperture_diameter_m"] / sim_cfg["grid_size"]
        atmosphere = build_atmosphere_from_config(
            pipeline.config, N=N, pixel_scale=pixel_scale, seed=seed
        )
        sensor = SHWFSSensor(
            n_subapertures=sim_cfg["n_subapertures"],
            pixels_per_subaperture=sim_cfg["detector_pixels_per_subaperture"],
            focal_length=sim_cfg["focal_length_m"],
            pitch=sim_cfg["mla_pitch_m"],
            wavelength=sim_cfg["wavelength_m"],
        )
        mask = get_aperture_mask(N, "circular")
        basis = zernike_basis(sim_cfg["n_zernike"], N)
        reconstructor = ModalReconstructor(
            sensor, basis, sim_cfg["n_zernike"], recon_cfg["svd_condition_number"]
        )
        dm = DMController(pipeline.config)

        # --- Warm-up + fit state model for LQG controllers ---
        import numpy.linalg as nla

        from reconstruction.classical import ZonalReconstructor

        _infl_rec = ZonalReconstructor(
            sensor, coupling=dm.coupling, actuator_positions=(dm.act_x, dm.act_y)
        )
        actuator_influence = nla.pinv(reconstructor.modal_matrix) @ _infl_rec.interaction_matrix

        from control.lqg import LQGController

        dt = sim_cfg["dt_s"]
        wavelength = sim_cfg["wavelength_m"]
        n_zernike = sim_cfg["n_zernike"]

        controllers_available = {
            "integrator": None,
            "lqg": LQGController(
                pipeline.config, reconstructor.modal_matrix, actuator_influence, dt
            ),
            "lqg_predictive": LQGController(
                pipeline.config, reconstructor.modal_matrix, actuator_influence, dt
            ),
        }

        # Warm-up sequence
        warmup = min(50, n_frames)
        warmup_z = np.zeros((warmup, n_zernike))
        for wk in range(warmup):
            atmosphere.evolve(dt)
            ph = atmosphere.get_integrated_phase_radians()
            ph_masked = apply_aperture_mask(ph, "circular")
            sx, sy = sensor.propagate(ph_masked)
            z = reconstructor.reconstruct(sx, sy)
            warmup_z[wk] = z
        for name, ctrl in controllers_available.items():
            if ctrl is None:
                continue
            ctrl.fit_state_model(warmup_z)
            ctrl.reset()
        atmosphere.reset()
        dm.reset_integrator()

        # --- Eval loop ---
        results = {c: {"strehl": [], "rms_wfe_nm": [], "frame": []} for c in controllers}
        for k in range(n_frames):
            atmosphere.evolve(dt)
            phase_rad = atmosphere.get_integrated_phase_radians()
            phase_masked = apply_aperture_mask(phase_rad, "circular")
            phase_m = phase_masked * (wavelength / (2 * np.pi))
            sx, sy = sensor.propagate(phase_masked)
            valid = sensor.get_valid_subaperture_mask()
            slopes_vec = np.concatenate([sx[valid], sy[valid]])

            # Integrator
            if "integrator" in controllers:
                _, residual_int = dm.closed_loop_step(
                    phase_m, get_aperture_mask(N, "circular"), gain=0.5
                )
                rms_int = float(
                    np.sqrt(np.mean((residual_int[mask] - residual_int[mask].mean()) ** 2))
                    / (wavelength / (2 * np.pi))
                )
                strehl_int = float(compute_strehl_ratio(rms_int))
                results["integrator"]["strehl"].append(strehl_int)
                results["integrator"]["rms_wfe_nm"].append(rms_int * 1e9)
                results["integrator"]["frame"].append(k)

            # LQG controllers (phase reconstructed from Kalman Zernike estimate,
            # same as control.lqg.compare_controllers; NOT via dm.command_matrix).
            for name in ("lqg", "lqg_predictive"):
                if name not in controllers:
                    continue
                ctrl = controllers_available[name]
                if name == "lqg_predictive":
                    ctrl.kf.predict()
                    _ = ctrl.kf.x_prior
                    ctrl.kf.update(slopes_vec)
                    zernike_est = ctrl.A @ ctrl.kf.x_post
                else:
                    ctrl.step(slopes_vec)
                    zernike_est = ctrl.kf.x_post
                phase_corr = np.tensordot(zernike_est, basis, axes=(0, 0)) * (wavelength / (2 * np.pi))
                residual = phase_m - phase_corr
                residual_masked = residual[mask]
                rms = float(np.sqrt(np.mean(residual_masked**2)) / (wavelength / (2 * np.pi)))
                strehl = float(compute_strehl_ratio(rms))
                results[name]["strehl"].append(strehl)
                results[name]["rms_wfe_nm"].append(rms * 1e9)
                results[name]["frame"].append(k)

        run_id = f"cl_{uuid.uuid4().hex[:8]}"
        _closedloop_runs[run_id] = {
            "run_id": run_id,
            "seed": seed,
            "n_frames": n_frames,
            "controllers": list(results.keys()),
            "results": results,
            "dt_s": dt,
        }

    return {
        "run_id": run_id,
        "seed": seed,
        "n_frames": n_frames,
        "controllers": list(results.keys()),
        "summary": {
            c: {
                "mean_strehl": float(np.mean(results[c]["strehl"])) if results[c]["strehl"] else 0.0,
                "mean_rms_wfe_nm": float(np.mean(results[c]["rms_wfe_nm"])) if results[c]["rms_wfe_nm"] else 0.0,
            }
            for c in results
        },
        "playback_ws": f"/api/ws/closed-loop?run_id={run_id}",
    }


@router.get("/closed-loop/run/{run_id}")
def closed_loop_get(run_id: str) -> dict[str, Any]:
    """Get a closed-loop run result by id (playback cache)."""
    run = _closedloop_runs.get(run_id)
    if run is None:
        from api.utils.errors import NotFoundError

        raise NotFoundError("closed-loop run", run_id)
    return run


@router.websocket("/ws/closed-loop")
async def closed_loop_ws(websocket: WebSocket, run_id: str = Query(...)):
    """
    WebSocket playback of a closed-loop run.

    Server messages carry mode:"playback" on every message.
    Streams one frame per message, paced by dt_s, capped at ~60 msgs/sec.
    """
    await websocket.accept()
    run = _closedloop_runs.get(run_id)
    if run is None:
        await websocket.send_json(
            {"type": "error", "code": "not_found", "message": f"run {run_id} not found", "mode": "playback"}
        )
        await websocket.close(code=1008)
        return

    try:
        n = run["n_frames"]
        dt = run["dt_s"]
        interval = max(dt, 1.0 / 60.0)
        last_send = 0.0
        import time

        for k in range(n):
            # Check for client control messages (non-blocking)
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.0)
                try:
                    data = json.loads(msg)
                    if data.get("type") == "stop":
                        await websocket.send_json({"type": "stopped", "mode": "playback"})
                        return
                except Exception:
                    pass
            except asyncio.TimeoutError:
                pass

            frame_msg = {
                "type": "frame",
                "run_id": run_id,
                "mode": "playback",
                "frame": k,
                "n_frames": n,
                "controllers": {
                    c: {
                        "strehl": run["results"][c]["strehl"][k]
                        if k < len(run["results"][c]["strehl"])
                        else None,
                        "rms_wfe_nm": run["results"][c]["rms_wfe_nm"][k]
                        if k < len(run["results"][c]["rms_wfe_nm"])
                        else None,
                    }
                    for c in run["controllers"]
                },
                "dt_s": dt,
            }
            await websocket.send_json(frame_msg)

            # Pace by dt_s (real-time playback)
            await asyncio.sleep(interval)

        await websocket.send_json({"type": "complete", "run_id": run_id, "mode": "playback"})
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for run %s", run_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("WebSocket error for run %s", run_id)
        try:
            await websocket.send_json(
                {"type": "error", "code": "internal", "message": str(exc), "mode": "playback"}
            )
        except Exception:
            pass
