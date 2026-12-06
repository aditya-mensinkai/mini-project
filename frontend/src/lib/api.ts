// Typed client for the FastAPI backend. If the backend is unreachable the
// app falls back to bundled demo data (see lib/demo.ts) so the presentation
// never breaks in front of judges.

const BASE = ""; // Vite dev-proxies /api -> backend; empty works when served same-origin.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const b = await res.json();
      msg = b?.detail || b?.error?.message || msg;
    } catch { /* ignore */ }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

// ---- types --------------------------------------------------------------
export interface Health {
  status: string;
  n_actuators: number;
  n_zernike: number;
  centroid_backend: string;
  models_loaded: { cnn: boolean; temporal: boolean };
}
export interface Reconstruct {
  method: string;
  zernike: number[];
  zernike_true: number[];
  phase_true: number[][];
  phase_recon: number[][];
  error_map: number[][];
  rms_wfe_nm: number;
  strehl: number;
}
export interface ActuatorMap {
  commands_um: number[];
  act_x: number[];
  act_y: number[];
  stroke_limit_um: number;
  n_actuators: number;
  n_clipped: number;
}
export interface FramePayload {
  index: number;
  incoming_phase: number[][];
  slopes_x: number[][];
  slopes_y: number[][];
  valid_mask: number[][];
  spot_image: number[][];
}
export interface ClosedLoop {
  times: number[];
  strehl_open: number[];
  strehl_closed: number[];
  strehl_pred: number[];
  rms_open_nm: number[];
  rms_closed_nm: number[];
  frames: { incoming: number[][]; residual: number[][]; dm_um: number[]; spot_image: number[][] }[];
  mean_strehl_open: number;
  mean_strehl_closed: number;
  mean_strehl_pred: number;
  n_actuators: number;
  act_x: number[];
  act_y: number[];
  stroke_limit_um: number;
}
export interface Estimate {
  r0_m: number;
  tau0_s: number;
  tau0_direct_s: number;
  wind_speed_ms: number;
  greenwood_freq_hz: number;
  [k: string]: number;
}
export interface Benchmark {
  reconstruction: { columns: string[]; rows: any[]; missing: boolean };
  controllers: { columns: string[]; rows: any[]; missing: boolean };
  latency: { columns: string[]; rows: any[]; missing: boolean };
}
export interface Slodar {
  altitudes_m: number[];
  cn2: number[];
  true_altitudes_m: number[];
  true_cn2: number[];
  l2_error: number;
  recovered_layer_altitudes: number[];
}
export interface About {
  title: string; challenge: string; pitch: string;
  attribution: { upstream: string; upstream_url: string; maintainer: string; repo_url: string };
  kpis: Record<string, any>;
}

export const api = {
  health: () => req<Health>("/api/health"),
  about: () => req<About>("/api/about"),
  criteria: () => req<{ criteria: { criterion: string; file: string }[] }>("/api/criteria"),
  benchmark: () => req<Benchmark>("/api/benchmark"),
  latency: () => req<any>("/api/latency"),
  slodar: () => req<Slodar>("/api/slodar"),
  simulate: (body: any) => req<{ source_id: string; n_frames: number }>("/api/simulate", { method: "POST", body: JSON.stringify(body) }),
  frame: (sid: string, i: number) => req<FramePayload>(`/api/frames/${sid}/${i}`),
  reconstruct: (source_id: string, frame_index: number, method: string) =>
    req<Reconstruct>("/api/reconstruct", { method: "POST", body: JSON.stringify({ source_id, frame_index, method }) }),
  actuators: (source_id: string, frame_index: number, method: string) =>
    req<ActuatorMap>("/api/actuators", { method: "POST", body: JSON.stringify({ source_id, frame_index, method }) }),
  estimate: (source_id: string) => req<Estimate>("/api/estimate", { method: "POST", body: JSON.stringify({ source_id }) }),
  closedLoop: (body: any) => req<ClosedLoop>("/api/closed-loop/run", { method: "POST", body: JSON.stringify(body) }),
  realSample: () => req<any>("/api/real/sample"),
  realProcess: async (files: FileList) => {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    const res = await fetch("/api/real/process", { method: "POST", body: fd });
    if (!res.ok) throw new ApiError(res.status, "upload failed");
    return res.json();
  },
};
