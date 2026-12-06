import type {
  HealthResponse,
  AboutResponse,
  SimulateRequest,
  SimulateResponse,
  FrameResponse,
  ReconstructResponse,
  EstimateResponse,
  ActuatorResponse,
  LatencyResponse,
  BenchmarkResponse,
  RunsResponse,
  ClosedLoopRunResponse,
  CriteriaResponse,
} from './schema';

const BASE = (import.meta as { env?: { VITE_API_BASE?: string } }).env?.VITE_API_BASE ?? '';

class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail?: string;

  constructor(status: number, code: string, message: string, detail?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let body: ApiError = { code: String(res.status), message: res.statusText, status: res.status, name: 'ApiError' };
    try {
      body = (await res.json()) as ApiError;
    } catch {
      // ignore parse errors; use defaults
    }
    throw new ApiError(res.status, body.code, body.message, body.detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const apiClient = {
  health: () => api<HealthResponse>('/api/health'),
  about: () => api<AboutResponse>('/api/about'),
  simulate: (body: SimulateRequest) =>
    api<SimulateResponse>('/api/simulate', { method: 'POST', body: JSON.stringify(body) }),
  frame: (sourceId: string, index: number) =>
    api<FrameResponse>(`/api/frames/${encodeURIComponent(sourceId)}/${index}`),
  reconstruct: (sourceId: string, frameIndex: number, method: string) =>
    api<ReconstructResponse>('/api/reconstruct', {
      method: 'POST',
      body: JSON.stringify({ source_id: sourceId, frame_index: frameIndex, method }),
    }),
  estimate: (sourceId: string, frameStart: number, frameEnd: number, method: string, dtS?: number | null) =>
    api<EstimateResponse>('/api/estimate', {
      method: 'POST',
      body: JSON.stringify({ source_id: sourceId, frame_start: frameStart, frame_end: frameEnd, method, dt_s: dtS ?? null }),
    }),
  actuators: (sourceId: string, frameIndex: number, method: string) =>
    api<ActuatorResponse>('/api/actuators', {
      method: 'POST',
      body: JSON.stringify({ source_id: sourceId, frame_index: frameIndex, method }),
    }),
  latency: (nRuns: number, warmupRuns: number) =>
    api<LatencyResponse>(`/api/latency?n_runs=${nRuns}&warmup_runs=${warmupRuns}`),
  benchmark: () => api<BenchmarkResponse>('/api/benchmark'),
  runs: (limit = 50) => api<RunsResponse>(`/api/runs?limit=${limit}`),
  closedLoopRun: (seed: number, nFrames: number, controllers: string[]) =>
    api<ClosedLoopRunResponse>('/api/closed-loop/run', {
      method: 'POST',
      body: JSON.stringify({ seed, n_frames: nFrames, controllers }),
    }),
  closedLoopGet: (runId: string) => api<ClosedLoopRunResponse>(`/api/closed-loop/run/${encodeURIComponent(runId)}`),
  criteria: () => api<CriteriaResponse>('/api/criteria'),
};

export { ApiError };
