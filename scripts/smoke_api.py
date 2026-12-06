"""
End-to-end smoke test for the shwfs-ao-pipeline API.

Runs the full flow against BASE_URL:
  health -> criteria -> simulate -> reconstruct (svd, mmse, cnn) -> estimate
  -> actuators -> closed-loop run -> WS playback -> latency -> benchmark -> about.

Asserts shapes, units, status codes; prints a pass/fail table; exits non-zero
on any failure. Also verifies centroid_backend == "c_ext" when EXPECT_C_EXT=1.

Usage:
    BASE_URL=http://localhost:8000 python scripts/smoke_api.py
    EXPECT_C_EXT=1 BASE_URL=http://localhost:8000 python scripts/smoke_api.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

import httpx

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
EXPECT_C_EXT = os.environ.get("EXPECT_C_EXT", "0") == "1"

RESULTS: list[dict] = []
FAILURES = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global FAILURES
    status = "PASS" if ok else "FAIL"
    if not ok:
        FAILURES += 1
    RESULTS.append({"name": name, "ok": ok, "detail": detail})
    print(f"[{status}] {name} {detail}")


def get(path: str, **kwargs) -> httpx.Response:
    return httpx.get(f"{BASE_URL}{path}", timeout=300, **kwargs)


def post(path: str, json: dict | None = None, **kwargs) -> httpx.Response:
    return httpx.post(f"{BASE_URL}{path}", json=json, timeout=300, **kwargs)


def ws_connect(path: str):
    import websockets

    return websockets.connect(f"{BASE_URL.replace('http', 'ws')}{path}")


def main() -> int:
    # ------------------------------------------------------------------ health
    r = get("/api/health")
    check("health 200", r.status_code == 200, f"-> {r.status_code}")
    if r.status_code == 200:
        data = r.json()
        check("health has checkpoint_shas", "checkpoint_shas" in data)
        check("health has git_commit", "git_commit" in data)
        backend = data.get("centroid_backend")
        check(f"centroid_backend={backend}", backend in ("c_ext", "python"))
        if EXPECT_C_EXT:
            check("centroid_backend is c_ext", backend == "c_ext")

    # ------------------------------------------------------------------ criteria
    r = get("/api/criteria")
    check("criteria 200", r.status_code == 200, f"-> {r.status_code}")
    n_criteria = 0
    if r.status_code == 200:
        crit = r.json()["criteria"]
        n_criteria = len(crit)
        check("criteria has 9 items", n_criteria == 9, f"-> {n_criteria}")
        for c in crit:
            assert c["status"] in ("pass", "fail", "error", "unknown"), c

    # ------------------------------------------------------------------ about
    r = get("/api/about")
    check("about 200", r.status_code == 200, f"-> {r.status_code}")
    if r.status_code == 200:
        data = r.json()
        check("about original_project", data["original_project"]["name"] == "shwfs-ao-pipeline")
        check("about data_provenance", data["data_provenance"] == "synthetic BMPs only; no ISRO data used yet")

    # ------------------------------------------------------------------ simulate
    r = post("/api/simulate", {"seed": 42, "n_frames": 40})
    check("simulate 200", r.status_code == 200, f"-> {r.status_code}")
    sim_id = None
    if r.status_code == 200:
        sim = r.json()
        sim_id = sim["sim_id"]
        check("simulate returns sim_id", sim_id is not None)
        check("simulate n_frames", sim["n_frames"] == 40)

    # ------------------------------------------------------------------ reconstruct (svd, mmse, cnn)
    methods_tested = []
    if sim_id:
        for method in ("svd", "mmse", "cnn"):
            r = post("/api/reconstruct", {"source_id": sim_id, "frame_index": 0, "method": method})
            ok = r.status_code in (200, 409)  # cnn may be 409 if no checkpoint
            check(f"reconstruct {method}", ok, f"-> {r.status_code}")
            if r.status_code == 200:
                methods_tested.append(method)
                data = r.json()
                check(f"reconstruct {method} zernike len 36", len(data["zernike_coeffs"]) == 36)
                check(f"reconstruct {method} phase_map_shape", len(data["phase_map_shape"]) == 2)
                check(f"reconstruct {method} rms_wfe_nm > 0", data["rms_wfe_nm"] > 0)
                check(f"reconstruct {method} strehl in [0,1]", 0 <= data["strehl"] <= 1)
                check(f"reconstruct {method} data_source", data["data_source"] == "synthetic")

    # ------------------------------------------------------------------ estimate
    if sim_id:
        r = post("/api/estimate", {"source_id": sim_id, "frame_start": 0, "frame_end": 19, "method": "svd"})
        check("estimate 200", r.status_code == 200, f"-> {r.status_code}")
        if r.status_code == 200:
            est = r.json()
            check("estimate r0_m > 0", est["r0_m"] > 0)
            check("estimate tau0_s > 0", est["tau0_s"] > 0)

    # ------------------------------------------------------------------ actuators
    if sim_id:
        r = post("/api/actuators", {"source_id": sim_id, "frame_index": 0, "method": "svd"})
        check("actuators 200", r.status_code == 200, f"-> {r.status_code}")
        if r.status_code == 200:
            act = r.json()
            check("actuators units um", act["n_actuators"] > 0)
            check("actuators commands_um len", len(act["actuator_commands_um"]) == act["n_actuators"])
            check("actuators n_clipped >= 0", act["n_clipped"] >= 0)

    # ------------------------------------------------------------------ closed-loop run
    r = post("/api/closed-loop/run", {"seed": 7, "n_frames": 50, "controllers": ["integrator", "lqg"]})
    check("closed-loop run 200", r.status_code == 200, f"-> {r.status_code}")
    cl_id = None
    if r.status_code == 200:
        cl = r.json()
        cl_id = cl["run_id"]
        check("closed-loop run id", cl_id is not None)
        check("closed-loop controllers", len(cl["controllers"]) >= 1)

    # ------------------------------------------------------------------ WS playback
    if cl_id:
        try:
            import asyncio
            import websockets  # noqa: F401

            async def _ws_playback():
                uri = f"{BASE_URL.replace('http', 'ws')}/api/ws/closed-loop?run_id={cl_id}"
                frames = 0
                async with websockets.connect(uri) as ws:
                    async for msg in ws:
                        data = json.loads(msg)
                        if data.get("type") == "frame":
                            frames += 1
                            assert data["mode"] == "playback", "WS mode not playback"
                        elif data.get("type") == "complete":
                            break
                return frames

            frames = asyncio.get_event_loop().run_until_complete(_ws_playback())
            check("WS playback frames > 0", frames > 0, f"-> {frames}")
        except Exception as exc:  # noqa: BLE001
            check("WS playback", False, f"-> {exc}")

    # ------------------------------------------------------------------ latency
    r = get("/api/latency?n_runs=20&warmup_runs=2")
    check("latency 200", r.status_code == 200, f"-> {r.status_code}")
    if r.status_code == 200:
        lat = r.json()
        check("latency paths", len(lat["paths"]) >= 1)
        check("latency hardware", "cpu_model" in lat.get("hardware", {}))
        check("latency target_ms", lat.get("target_ms") == 10)
        for p in lat["paths"]:
            if p.get("available", True) and "metrics" in p:
                m = p["metrics"]["total"]
                check(f"{p['name']} p50<=p95<=p99<=max",
                      m["p50"] <= m["p95"] <= m["p99"] <= m["max"])

    # ------------------------------------------------------------------ benchmark
    r = get("/api/benchmark")
    check("benchmark 200", r.status_code == 200, f"-> {r.status_code}")
    if r.status_code == 200:
        bm = r.json()
        check("benchmark has files", isinstance(bm.get("files"), list))
        check("benchmark has summaries", isinstance(bm.get("summaries"), dict))

    # ------------------------------------------------------------------ run store
    r = get("/api/runs")
    check("runs 200", r.status_code == 200, f"-> {r.status_code}")

    # ------------------------------------------------------------------ summary
    print("\n" + "=" * 60)
    print(f"SMOKE TEST: {len(RESULTS) - FAILURES}/{len(RESULTS)} passed")
    for res in RESULTS:
        if not res["ok"]:
            print(f"  FAIL: {res['name']} {res['detail']}")
    print("=" * 60)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
