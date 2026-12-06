# API Demo Script — 3-minute judge walkthrough

Prerequisites: server running on `http://localhost:8000` (`make api` or `docker compose up`).

All examples use `curl` from the repo root. `BASE_URL` defaults to `http://localhost:8000`.

## 1. Health check — confirm the service is alive

```bash
curl -s $BASE_URL/api/health | python3 -m json.tool | head -30
```

Look for `"centroid_backend": "c_ext"` (or `"python"` fallback), `"status": "ok"`, and `"git_commit"`.

## 2. Simulate — generate a synthetic SH-WFS source

```bash
curl -s -X POST $BASE_URL/api/simulate \
  -H "Content-Type: application/json" \
  -d '{"seed": 42, "n_frames": 40}' | python3 -m json.tool
```

Returns `sim_id` plus metadata (`n_frames`, `n_zernike`, `grid_size`, `r0_m`). The source is cached under `results/api_cache/<sim_id>.npz`.

## 3. Reconstruct — wavefront reconstruction (SVD / MMSE / CNN)

```bash
SIM_ID=$(curl -s -X POST $BASE_URL/api/simulate \
  -H "Content-Type: application/json" \
  -d '{"seed": 42, "n_frames": 40}' | python3 -c "import sys,json; print(json.load(sys.stdin)['sim_id'])")

curl -s -X POST $BASE_URL/api/reconstruct \
  -H "Content-Type: application/json" \
  -d "{\"source_id\": \"$SIM_ID\", \"frame_index\": 0, \"method\": \"svd\"}" | python3 -m json.tool
```

Look for `"rms_wfe_nm"` (piston-excluded), `"strehl"` in `[0, 1]`, `"data_source": "synthetic"`, and `"zernike_coeffs"` length 36.

Repeat with `"method": "mmse"` and `"method": "cnn"` (CNN returns 409 if no checkpoint is trained).

## 4. Estimate — turbulence parameters r₀ and τ₀

```bash
curl -s -X POST $BASE_URL/api/estimate \
  -H "Content-Type: application/json" \
  -d "{\"source_id\": \"$SIM_ID\", \"frame_start\": 0, \"frame_end\": 19, \"method\": \"svd\"}" | python3 -m json.tool
```

Look for `"r0_m" > 0` and `"tau0_s" > 0`.

## 5. Actuators — DM commands in µm

```bash
curl -s -X POST $BASE_URL/api/actuators \
  -H "Content-Type: application/json" \
  -d "{\"source_id\": \"$SIM_ID\", \"frame_index\": 0, \"method\": \"svd\"}" | python3 -m json.tool
```

Look for `"n_actuators" > 0`, `"actuator_commands_um"` length == `n_actuators`, `"n_clipped" >= 0`.

## 6. Closed-loop run + WS playback

```bash
curl -s -X POST $BASE_URL/api/closed-loop/run \
  -H "Content-Type: application/json" \
  -d '{"seed": 7, "n_frames": 50, "controllers": ["integrator", "lqg"]}' | python3 -m json.tool
```

Returns `run_id` and `playback_ws`. Open the WebSocket in a browser or with `websocat`:

```bash
websocat $BASE_URL/api/ws/closed-loop?run_id=<run_id>
```

Each message carries `"mode": "playback"` plus per-controller `strehl` and `rms_wfe_nm` for one frame, paced by `dt_s` (~60 msgs/sec cap). Ends with `{"type": "complete", ...}`.

## 7. Criteria — machine-verifiable checklist (Phase 4d)

```bash
curl -s $BASE_URL/api/criteria | python3 -m json.tool
```

Returns 9 criteria each with `status` in `{pass, fail, error, unknown}`.

## 8. Latency benchmark

```bash
curl -s "$BASE_URL/api/latency?n_runs=20&warmup_runs=2" | python3 -m json.tool
```

Look for per-path `metrics.total` with `p50 <= p95 <= p99 <= max` and `target_ms: 10`.

## Expected outcome

Every endpoint returns 200, Strehl > 0.98 for reconstruction, centroid backend active, and latency well under 10 ms. If any check fails, the JSON body carries an `error` object rather than a bare 500.
