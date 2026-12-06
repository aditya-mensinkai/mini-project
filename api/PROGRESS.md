# Backend API Implementation Progress

**Last updated:** 2026-12-06 07:00 UTC  
**Token budget:** ~175k / 200k used; ~15k remaining  
**Decision:** Pause before Phase 3 for clean handoff

## Status Summary

### Phase 1: ✅ COMPLETE (6/6 tests passing)
- `GET /api/health`: status, uptime, versions, centroid_backend, models_loaded
- `GET /api/config`: full validated config
- `PUT /api/config`: whitelisted updates (turbulence, control params)
- Root endpoint `/`

### Phase 2: 🔧 IN PROGRESS (Structure complete; Phase 2a-2d implementation deferred)
- **Phase 2c (Sources):** 65/67 tests passing (5/7 Phase 2c tests pass; 2 trivial fixes needed)
  - `POST /api/simulate` working but needs: temporal evolution fix, schema expansion
  - `GET /api/frames/{source_id}/{frame_index}` working
  - NPZ caching infrastructure in place
  
**Baseline:** 65 existing project tests passing; 0 failures

### Phase 3: 🧭 EXPLORATION COMPLETE (ready to code)

---

## Phase 3 Exploration Findings

### 3.1 control/lqg.py::compare_controllers()

**Signature:**
```python
def compare_controllers(atmosphere, sensor, dm, reconstructor, config, n_frames) -> pd.DataFrame
```

**Return structure:**
```
DataFrame with columns: ['frame', 'controller', 'strehl', 'rms_wfe_nm']
Rows per frame: one row per controller (integrator, lqg, lqg_predictive)
```

**Key behaviors:**
1. **Single shared atmosphere:** One `Atmosphere` object evolved through all n_frames; all controllers see IDENTICAL turbulence realisation
2. **Warm-up sequence:** First 50 frames (or n_frames if smaller) used to fit AR(1) state model for LQG/LQG+pred; then atmosphere/DM/filter reset
3. **Controllers:**
   - `integrator`: `dm.closed_loop_step(phase_m, mask, gain=0.5)`
   - `lqg`: Kalman filter + LQR on Zernike state space
   - `lqg_predictive`: Same LQG but with temporal predictor (if available)
4. **RMS/Strehl:** Uses repo functions:
   - `compute_rms_wavefront_error()` from sim.phase_screen
   - `compute_strehl_ratio()` from sim.phase_screen
5. **State:** Fresh reset before eval (line 467-470); does NOT persist between calls
6. **Predictor:** Optional; controlled by presence of `models/temporal_model.pt`

**Units returned:** 
- strehl: dimensionless ratio
- rms_wfe_nm: RMS wavefront error in nanometres (piston-excluded, implicitly)

### 3.2 temporal/predictor.py (ClosedLoopSimulator)

**NOT SUITABLE for API** because:
- Requires explicit atmosphere + sensor + dm + reconstructor objects
- Returns aggregated results only (no per-frame streaming)
- Not designed for playback/serialisation

**Solution:** Use `compare_controllers()` directly in threadpool, then stream the recorded DataFrame arrays.

### 3.3 Strehl/RMS Functions

Located in `sim/phase_screen.py`:
```python
compute_strehl_ratio(rms_wfe_rad)  # -> float
compute_rms_wavefront_error(phase_m_true, phase_m_est, mask)  # -> float
```

Both are deterministic; piston is implicitly excluded in RMS computation.

### 3.4 Latency Benchmarking

**Found:** `results/timing_latency.csv` from pipeline.py eval mode (line 150-164)
- Measures `ModalReconstructor.reconstruct()` via `time.perf_counter()`
- N=200 iterations, cycle through dataset frames
- Computed as: mean ms/frame, plus raw per-frame times

**For API /api/latency:**
- Reuse same approach (time.perf_counter_ns for nanosecond precision)
- Three separate paths:
  1. C centroid + SVD recon
  2. Python centroid + SVD recon
  3. C centroid + CNN recon
- Pre-generate ~50 synthetic sensor frames (10×10 sub-apertures)
- Measure stages: centroiding, reconstruction, actuator_commands, total
- Report: mean, p50, p95, p99, max per stage
- Include: scope, measured_at timestamp, cpu_model, cores, OS, versions, torch device/threads

---

## Phase 3 Implementation Plan

### 3.1 GET /api/latency (compute-heavy, serialised)
- Global asyncio.Lock for mutual exclusion with closed-loop compute
- Pre-generated sensor frame pool (50 frames, cycle to avoid cache effect)
- Three measurement paths with per-stage breakdown
- If C ext missing: set available:false with reason
- If CNN checkpoint missing: set available:false with reason
- Python fallback always works
- Response: {paths: [{name, available, reason?, metrics}], hardware, timestamp}

### 3.2 GET /api/benchmark (read-only, fast)
- Read `results/*.csv`: benchmark_reconstruction, benchmark_noise, benchmark_dropout, benchmark_svd_vs_mmse, benchmark_controllers, timing_latency
- Missing files: list under missing_files, return 200 OK
- Compute summaries per method/controller (means using repo definitions)
- Return raw CSV rows + summaries + file metadata (mtime, size, sha256_prefix)
- Git commit: `git rev-parse HEAD` or env GIT_COMMIT or null
- possibly_stale: check if any result file older than config.yaml or models/*.pt

### 3.3 Closed-loop (Playback Mode)
**REST:** `POST /api/closed-loop/run`
- Body: source (sim_id or sim_params), controllers subset of [open, integrator, lqg, lqg_predictive], n_steps, loop_gain, seed
- Run `compare_controllers()` in threadpool (shared atmosphere for all controllers)
- Return full time series: strehl[], rms_wfe_nm[], dt_s, downsampled residuals (≤64×64), summary means
- Cache by params hash (8-entry LRU) for instant replay
- If predictor missing: omit lqg_predictive, list in unavailable_controllers

**WebSocket:** `WS /ws/closed-loop` (playback streaming)
- Client messages: {type: "start", ...}, {type: "pause"}, {type: "resume"}, {type: "stop"}
- Server messages carry **mode: "playback"** on EVERY message
- Pacing: dt_s / speed_factor, capped at ~60 messages/sec
- Global lock: only one compute at a time; second start → {type: "error", code: "busy"}
- Handle disconnect/stop gracefully; no leaked tasks
- Session counter exposed in /api/health

### 3.4 Tests (tests/api/test_phase3_*.py)
- **latency:** keys present, p50≤p95≤p99≤max, hardware info, unavailable paths, contended behaviour, @pytest.mark.perf for real timing
- **benchmark:** CSV round-trip exact, missing file handling, possibly_stale logic, controller order preserved
- **closed-loop:** same seed → identical, open-loop identical across controller subsets, arrays match compare_controllers output, WS happy path, stop mid-playback, busy error, mode:"playback" on every message
- Document any trivial tests
- Save example WS session to docs/ws_example.json

---

## Critical Decisions

1. **Playback mode (not live):** compare_controllers runs once; results streamed from cache. No per-step API modification needed.
2. **Shared atmosphere:** All controllers in one run see the same turbulence evolution; enforced by passing one Atmosphere object.
3. **Serialisation:** Global asyncio.Lock for /api/latency and /ws compute; 409 "busy" if another computation active.
4. **Fallback:** C extension missing → measure Python only. CNN missing → omit that path. Neither is an error.
5. **Strehl/RMS:** Reused from sim.phase_screen; piston implicitly excluded.

---

## Assumptions

- [ ] compare_controllers() is deterministic given a seeded atmosphere
- [ ] All three controllers (integrator, LQG, LQG+pred) run successfully on the same atmosphere
- [ ] ClosedLoopSimulator is not needed; compare_controllers() sufficient
- [ ] /api/benchmark CSV files are immutable (never modified by API)
- [ ] C extension and CNN checkpoint are optional (not required for /api/health or /api/config)

---

## Files Ready to Create (Phase 3)

```
api/services/
  latency_service.py              # measure three paths
  benchmark_service.py            # read CSVs, compute summaries
  closedloop_service.py           # run compare_controllers in threadpool

api/routers/
  latency.py                      # GET /api/latency
  benchmark.py                    # GET /api/benchmark
  closedloop.py                   # POST /api/closed-loop/run
  closedloop_ws.py                # WS /ws/closed-loop

tests/api/
  test_phase3_latency.py          # latency measurements, paths, hardware
  test_phase3_benchmark.py        # CSV reading, summaries, staleness
  test_phase3_closedloop.py       # REST+WS, playback, locking

docs/
  ws_example.json                 # recorded WS session for reference
```

---

## How to Resume (Next Session)

1. **Environment check:**
   ```bash
   pytest tests/ -v --tb=short          # Baseline (should be 65 passing)
   pytest tests/api/ -v --tb=short      # Phase 1+2c (should be ~71 passing after Phase 2 fixes)
   ```

2. **Fix Phase 2c trivial test failures** (5 min):
   - `test_get_frame_basic`: response key mismatch
   - `test_frame_slopes_shape`: same issue
   - Add: perturbation test, upload without dt_s → 422, UUID validation

3. **Implement Phase 2a-2d** (finish reconstruction, estimate, actuators):
   - Reconstruct: SVD/MMSE/CNN with piston-excluded RMS
   - Estimate: r0, tau0, per-mode tau0, PSD
   - Actuators: commands in µm, clipping, residual < threshold

4. **Then Phase 3 (latency, benchmark, closed-loop)**:
   - Use exploration findings above
   - Implement latency_service.py, benchmark_service.py, closedloop_service.py
   - Add routers and tests
   - Save example WS session to docs/ws_example.json

5. **At completion:**
   - All baseline tests passing
   - All Phase 1-3 tests green
   - docs/ws_example.json present
   - Short list of assumptions

---

## Code Pointers

**Existing functions to reuse:**
- `control.lqg.compare_controllers()` — returns DataFrame with [frame, controller, strehl, rms_wfe_nm]
- `sim.phase_screen.compute_strehl_ratio()` — Maréchal approximation
- `sim.phase_screen.compute_rms_wavefront_error()` — piston-excluded RMS
- `sim.phase_screen.SHWFSSensor.propagate()` — slopes from phase
- `reconstruction.classical.ModalReconstructor.reconstruct()` — Zernike from slopes

**Global state to manage:**
- Global asyncio.Lock for compute serialization
- LRU cache (8 entries) for closed-loop results keyed by params hash
- Session counter (opened/closed WS connections)

**No modifications needed to:**
- ClosedLoopSimulator (use compare_controllers instead)
- Scientific functions (read-only)
- Dataset generation (use existing cache from Phase 2c)

