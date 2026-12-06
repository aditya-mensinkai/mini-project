// Observed API response shapes (typed from docs/openapi.json + live responses).
// Fields not present in a given response are optional; code must guard on them.

declare module 'plotly.js-dist-min' {
  export type Data = any;
  export type Layout = any;
  export type PlotParams = any;
}

export type DataSource = 'synthetic' | 'uploaded' | 'recorded';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  uptime_s: number;
  versions: { python: string; numpy: string; torch: string };
  centroid_backend: 'c_ext' | 'python';
  models_loaded: Record<string, boolean>;
  device: string;
  checkpoint_shas: Record<string, string>;
  git_commit: string | null;
  api_version: string;
}

export interface AboutResponse {
  original_project: { name: string; url: string; author: string; license: string };
  maintainer: { name: string; fork: string };
  license: { id: string; summary: string };
  citations: Array<{ title: string; repository_code: string; version: string }>;
  contributions: Array<{ heading: string; body: string }>;
  contributions_filled: boolean;
  data_provenance: string;
}

export interface SimulateRequest {
  seed?: number;
  n_frames?: number;
  r0_override?: number | null;
}

export interface SimulateResponse {
  sim_id: string;
  n_frames: number;
  n_subapertures: number;
  n_zernike: number;
  grid_size: number;
  r0_m: number;
  seed: number;
  has_ground_truth: boolean;
}

export interface FrameResponse {
  source_id: string;
  frame_index: number;
  shape: [number, number];
  slopes_x_min?: number;
  slopes_x_max?: number;
  slopes_y_min?: number;
  slopes_y_max?: number;
}

export interface ReconstructResult {
  method: string;
  zernike_coeffs: number[];
  phase_map_shape: [number, number];
  phase_map_values: number[];
  rms_wfe_nm: number;
  strehl: number;
  latency_ms: number;
  data_source: string;
}

export interface ReconstructResponse {
  results?: Record<string, ReconstructResult>;
  method?: string;
  zernike_coeffs?: number[];
  phase_map_shape?: [number, number];
  phase_map_values?: number[];
  rms_wfe_nm?: number;
  strehl?: number;
  latency_ms?: number;
  data_source?: string;
}

export interface EstimateResponse {
  r0_m: number;
  r0_m_std?: number;
  tau0_s: number;
  tau0_s_std?: number;
  tau0_direct_s: number;
  wind_speed_ms: number;
  greenwood_freq_hz: number;
  per_mode_tau0_s: number[];
  psd_frequencies_hz?: number[];
  psd_values?: number[];
  knee_frequency_hz?: number;
  data_source: string;
}

export interface ActuatorResponse {
  actuator_commands_um: number[];
  actuator_commands_m: number[];
  actuator_positions_x: number[];
  actuator_positions_y: number[];
  n_actuators: number;
  clipped_flags: boolean[];
  n_clipped: number;
  stroke_limit_um: number;
  coupling: number;
  data_source: string;
}

export interface LatencyPathMetrics {
  mean: number;
  p50: number;
  p95: number;
  p99: number;
  max: number;
  n: number;
}

export interface LatencyPath {
  name: string;
  available: boolean;
  reason?: string;
  metrics?: Record<string, LatencyPathMetrics>;
}

export interface LatencyResponse {
  paths: LatencyPath[];
  hardware: {
    cpu_model: string;
    cores: number;
    os: string;
    python_version: string;
    numpy_version: string;
    torch_version: string;
    torch_device: string;
    torch_threads: number;
  };
  scope: string;
  measured_at: string;
  target_ms: number;
  centroid_backend: 'c_ext' | 'python';
  contended: boolean;
}

export interface BenchmarkFile {
  name: string;
  mtime_iso: number;
  size: number;
  sha256_prefix: string;
}

export interface BenchmarkSummary {
  rows: number;
  columns: string[];
  data: Record<string, unknown>[];
}

export interface BenchmarkResponse {
  files: BenchmarkFile[];
  summaries: Record<string, BenchmarkSummary>;
}

export interface RunRecord {
  id: string;
  type: string;
  status: string;
  source_id: string | null;
  data_source: DataSource | null;
  created_at: string;
  duration_ms: number;
}

export interface RunsResponse {
  runs: RunRecord[];
}

export interface ClosedLoopRunResponse {
  run_id: string;
  seed: number;
  n_frames: number;
  controllers: string[];
  summary: Record<string, { mean_strehl: number; mean_rms_wfe_nm: number }>;
  playback_ws: string;
}

export interface ClosedLoopFrame {
  type: 'frame' | 'complete' | 'error' | 'stopped';
  run_id?: string;
  mode?: string;
  frame?: number;
  n_frames?: number;
  controllers?: Record<string, { strehl: number | null; rms_wfe_nm: number | null }>;
  dt_s?: number;
}

export interface CriteriaItem {
  criterion: string;
  code_location: string;
  verify_endpoint: string;
  status: 'pass' | 'fail' | 'error' | 'unknown';
  evidence: Record<string, unknown>;
  duration_ms: number;
  checked_at: string;
}

export interface CriteriaResponse {
  criteria: CriteriaItem[];
}

export interface ApiError {
  code: string;
  message: string;
  detail?: string;
  status?: number;
  name?: string;
}
