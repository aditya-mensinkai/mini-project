// Offline demo data. Used only when the backend is unreachable, so the
// presentation still runs. Values mirror results/ (README benchmarks).
import type { ClosedLoop, Reconstruct, Slodar, Estimate } from "./api";

const N = 64;

function phaseField(t: number, amp = 1): number[][] {
  const out: number[][] = [];
  for (let y = 0; y < N; y++) {
    const row: number[] = [];
    for (let x = 0; x < N; x++) {
      const u = (x / N - 0.5) * 2, v = (y / N - 0.5) * 2;
      const r2 = u * u + v * v;
      const val =
        amp * (0.5 * Math.sin(3 * u + t) * Math.cos(2 * v - t * 0.7) +
               0.3 * Math.sin(5 * u - 1.7 * v + t * 1.3) * (1 - r2) +
               0.2 * Math.cos(2.2 * r2 * 6 - t));
      row.push(r2 <= 1 ? val : 0);
    }
    out.push(row);
  }
  return out;
}

const round = (a: number[][]) => a.map((r) => r.map((v) => Math.round(v * 1e4) / 1e4));

function spotImage(t: number): number[][] {
  const pp = 8, ns = 10, H = pp * ns;
  const img = Array.from({ length: H }, () => new Array(H).fill(0));
  for (let i = 0; i < ns; i++)
    for (let j = 0; j < ns; j++) {
      const cx = j * pp + pp / 2 + Math.sin(t + i) * 1.2;
      const cy = i * pp + pp / 2 + Math.cos(t + j) * 1.2;
      for (let y = 0; y < pp; y++)
        for (let x = 0; x < pp; x++) {
          const px = j * pp + x, py = i * pp + y;
          img[py][px] += 0.9 * Math.exp(-((px - cx) ** 2 + (py - cy) ** 2) / 1.4);
        }
    }
  return img;
}

export function demoClosedLoop(
  n = 60,
  opts: { r0?: number; wind?: number; controller?: string } = {},
): ClosedLoop {
  // Poorer seeing (small r0) and higher wind lower the achievable Strehl.
  const q = Math.min(1, Math.max(0.35, (opts.r0 ?? 0.15) / 0.25)) *
            Math.max(0.55, 1 - (opts.wind ?? 8) / 70);
  const openBase = 0.15 + 0.35 * q;
  const closedBase = opts.controller === "open" ? openBase : 0.55 + 0.4 * q;
  const amp = 0.6 + 0.9 * (1 - q);
  const resFactor = opts.controller === "open" ? 1 : 0.08;
  const times: number[] = [], so: number[] = [], sc: number[] = [], sp: number[] = [];
  const ro: number[] = [], rc: number[] = [];
  const frames: ClosedLoop["frames"] = [];
  for (let k = 0; k < n; k++) {
    const open = Math.max(0.04, Math.min(0.9, openBase + 0.12 * Math.sin(k * 0.6)));
    const closed = Math.min(0.99, closedBase + 0.08 * Math.sin(k * 0.6 + 0.5));
    const pred = opts.controller === "lqg_predictive" ? Math.min(0.995, closed + 0.02) : closed;
    times.push(k); so.push(+open.toFixed(4)); sc.push(+closed.toFixed(4)); sp.push(+pred.toFixed(4));
    ro.push(+(400 * (1 - open)).toFixed(1)); rc.push(+(25 * (1 - closed)).toFixed(2));
    const inc = phaseField(k * 0.4, amp);
    const res = inc.map((row, y) => row.map((v, x) => v * resFactor + 0.02 * Math.sin(x * 0.3 + y * 0.2)));
    frames.push({
      incoming: round(inc),
      residual: round(res),
      dm_um: Array.from({ length: 127 }, (_, a) => +(2.5 * Math.sin(a * 0.7 + k * 0.5)).toFixed(3)),
      spot_image: spotImage(k * 0.5),
    });
  }
  const mean = (a: number[]) => +(a.reduce((s, v) => s + v, 0) / a.length).toFixed(4);
  const ax: number[] = [], ay: number[] = [];
  for (let i = -5; i <= 5; i++) for (let j = -5; j <= 5; j++) {
    const x = i / 5, y = j / 5; if (x * x + y * y <= 1) { ax.push(+x.toFixed(3)); ay.push(+y.toFixed(3)); }
  }
  return {
    times, strehl_open: so, strehl_closed: sc, strehl_pred: sp,
    rms_open_nm: ro, rms_closed_nm: rc, frames,
    mean_strehl_open: mean(so), mean_strehl_closed: mean(sc), mean_strehl_pred: mean(sp),
    n_actuators: ax.length, act_x: ax, act_y: ay, stroke_limit_um: 5,
  };
}

export function demoReconstruct(method = "svd"): Reconstruct {
  const truth = phaseField(0.3, 1.0);
  const scale = method === "cnn" ? 0.03 : 0.12;
  const recon = truth.map((r, y) => r.map((v, x) => v * (1 - scale) + scale * 0.4 * Math.sin(x * 0.4 + y)));
  const err = truth.map((r, y) => r.map((v, x) => recon[y][x] - v));
  const rms = method === "cnn" ? 2.7 : 9.7;
  return {
    method, zernike: truth[0].slice(0, 36).map((v) => +v.toFixed(4)),
    zernike_true: truth[1].slice(0, 36).map((v) => +v.toFixed(4)),
    phase_true: round(truth), phase_recon: round(recon), error_map: round(err),
    rms_wfe_nm: rms, strehl: Math.exp(-((rms * 2 * Math.PI / 550) ** 2)),
  };
}

export const demoBenchmark = {
  reconstruction: {
    columns: ["frame", "rms_classical", "rms_cnn", "strehl_classical", "strehl_cnn"],
    rows: Array.from({ length: 60 }, (_, k) => ({ frame: k, rms_classical: 9.7, rms_cnn: 2.7, strehl_classical: 0.9877, strehl_cnn: 0.9991 })),
    missing: false,
  },
  controllers: {
    columns: ["frame", "controller", "strehl", "rms_wfe_nm"],
    rows: Array.from({ length: 60 }, (_, k) => [
      { frame: k, controller: "integrator", strehl: 0.965, rms_wfe_nm: 16.1 },
      { frame: k, controller: "lqg", strehl: 0.870, rms_wfe_nm: 32.3 },
      { frame: k, controller: "lqg_predictive", strehl: 0.870, rms_wfe_nm: 32.2 },
    ]).flat(),
    missing: false,
  },
  latency: { columns: ["method", "ms_per_frame"], rows: [{ method: "SVD_matmul", ms_per_frame: 0.3 }], missing: false },
};

export const demoSlodar: Slodar = {
  altitudes_m: [0, 1333, 2667, 4000, 5333, 6667, 8000, 9333, 10667, 12000],
  cn2: [0.55, 0.05, 0.04, 0.22, 0.06, 0.03, 0.09, 0.02, 0.01, 0.01],
  true_altitudes_m: [0, 5000, 10000], true_cn2: [0.6, 0.3, 0.1],
  l2_error: 0.51, recovered_layer_altitudes: [0, 4800, 9800],
};

export const demoEstimate: Estimate = {
  r0_m: 0.152, tau0_s: 0.0358, tau0_direct_s: 0.048, wind_speed_ms: 9.4,
  greenwood_freq_hz: 27.9,
};