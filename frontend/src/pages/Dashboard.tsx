import { useEffect, useRef, useState } from "react";
import { Panel } from "../components/Panel";
import { Heatmap } from "../components/Heatmap";
import { Plot } from "../components/Plot";
import { api, type ClosedLoop } from "../lib/api";
import { demoClosedLoop } from "../lib/demo";
import { useUI } from "../state/ui";

type Controller = "open" | "integrator" | "lqg" | "lqg_predictive";

export function Dashboard() {
  const { setDemo } = useUI();
  const [r0, setR0] = useState(0.15);
  const [wind, setWind] = useState(8);
  const [nFrames, setNFrames] = useState(60);
  const [flux, setFlux] = useState(1000);
  const [method, setMethod] = useState("svd");
  const [controller, setController] = useState<Controller>("integrator");
  const [gain, setGain] = useState(0.5);
  const [result, setResult] = useState<ClosedLoop | null>(null);
  const [loading, setLoading] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [k, setK] = useState(0);
  const [view3d, setView3d] = useState(false);
  const timer = useRef<number | null>(null);

  async function run() {
    setLoading(true);
    try {
      const res = await api.closedLoop({
        r0_m: r0, wind_speed_ms: wind, n_frames: nFrames, gain, seed: 7,
        predictive: controller === "lqg_predictive",
      });
      setResult(res); setK(0); setPlaying(true); setDemo(false);
    } catch {
      const res = demoClosedLoop(nFrames);
      setResult(res); setK(0); setPlaying(true); setDemo(true);
    } finally {
      setLoading(false);
    }
  }

  // playback loop
  useEffect(() => {
    if (!playing || !result) return;
    timer.current = window.setInterval(() => {
      setK((v) => (v + 1) % result.frames.length);
    }, 90);
    return () => { if (timer.current) window.clearInterval(timer.current); };
  }, [playing, result]);

  useEffect(() => { run(); /* initial auto-run */ // eslint-disable-next-line
  }, []);

  const frame = result?.frames[k];
  const mean = result?.mean_strehl_closed ?? 0;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Live Closed-Loop Dashboard</h1>
          <p className="text-sm text-slate-400">Simulated turbulence → sensing → reconstruction → DM correction, replayed frame by frame.</p>
        </div>
        {result && (
          <div className="flex items-center gap-3 font-mono text-sm">
            <span className="rounded-md border border-white/10 px-3 py-1">frame {k + 1}/{result.frames.length}</span>
            <span className="rounded-md border border-accent/40 bg-accent/10 px-3 py-1 text-accent-soft">
              mean Strehl {mean.toFixed(4)}
            </span>
          </div>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        {/* Controls */}
        <Panel title="Control panel" className="h-fit">
          <div className="space-y-4">
            <Slider label="r₀ (Fried)" value={r0} min={0.05} max={0.5} step={0.01} suffix=" m" onChange={setR0} />
            <Slider label="Wind speed" value={wind} min={0} max={40} step={1} suffix=" m/s" onChange={setWind} />
            <Slider label="Frames" value={nFrames} min={10} max={150} step={5} onChange={setNFrames} />
            <Slider label="Flux" value={flux} min={100} max={5000} step={100} suffix=" ph" onChange={setFlux} />
            <Field label="Reconstructor">
              <select value={method} onChange={(e) => setMethod(e.target.value)} className={selCls}>
                <option value="svd">SVD (classical)</option>
                <option value="mmse">MMSE (Bayesian)</option>
                <option value="cnn">CNN / UNet</option>
              </select>
            </Field>
            <Field label="Controller">
              <select value={controller} onChange={(e) => setController(e.target.value as Controller)} className={selCls}>
                <option value="open">Open loop</option>
                <option value="integrator">Integrator</option>
                <option value="lqg">LQG</option>
                <option value="lqg_predictive">LQG + Predictive</option>
              </select>
            </Field>
            <Slider label="Loop gain" value={gain} min={0.1} max={1} step={0.05} onChange={setGain} />
            <div className="flex gap-2 pt-1">
              <button onClick={run} disabled={loading} className="flex-1 rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-ink-900 shadow-glow disabled:opacity-50">
                {loading ? "Running…" : "▶ Run"}
              </button>
              <button onClick={() => setPlaying((p) => !p)} className="rounded-lg border border-white/15 px-3 py-2 text-sm hover:bg-white/5">
                {playing ? "❚❚" : "▶"}
              </button>
              <button onClick={() => { setK(0); setPlaying(false); }} className="rounded-lg border border-white/15 px-3 py-2 text-sm hover:bg-white/5">⟲</button>
            </div>
            <input type="range" min={0} max={(result?.frames.length ?? 1) - 1} value={k}
              onChange={(e) => setK(+e.target.value)} className="w-full accent-accent" />
          </div>
        </Panel>

        {/* Live grid */}
        <div className="grid gap-4 md:grid-cols-2">
          <Panel title="① Incoming distorted wavefront" actions={
            <button onClick={() => setView3d((v) => !v)} className="rounded-md border border-white/15 px-2 py-0.5 text-[11px] hover:bg-white/5">
              {view3d ? "2D heatmap" : "3D surface"}
            </button>
          }>
            {loading && <Skeleton h={220} />}
            {!loading && frame && (view3d
              ? <Surface data={frame.incoming} />
              : <Heatmap data={frame.incoming} height={220} unit="phase (rad)" />)}
          </Panel>

          <Panel title="② SH-WFS spot pattern" subtitle="10×10 lenslets">
            {frame && <Heatmap data={frame.spot_image} circular={false} height={220} unit="detector intensity" />}
          </Panel>

          <Panel title="③ DM actuator map" subtitle={`stroke in µm (limit ±${result?.stroke_limit_um ?? 5})`}>
            {frame && result && <ActuatorMap dm={frame.dm_um} x={result.act_x} y={result.act_y} limit={result.stroke_limit_um} />}
          </Panel>

          <Panel title="④ Residual wavefront (after correction)">
            {frame && <Heatmap data={frame.residual} cmap="rdbu" symmetric height={220} unit="residual phase (rad)" />}
          </Panel>
        </div>
      </div>

      {/* Strehl chart */}
      <Panel title="Strehl ratio vs time" subtitle="open loop · closed loop · predictive">
        {result && (
          <Plot
            data={[
              line(result.times, result.strehl_open, "open loop", "#f59e0b"),
              line(result.times, result.strehl_closed, "closed loop", "#22d3ee"),
              line(result.times, result.strehl_pred, "predictive", "#a78bfa"),
            ]}
            layout={{
              height: 300,
              xaxis: { title: "time (ms)" }, yaxis: { title: "Strehl", range: [0, 1.02] },
              shapes: [{ type: "line", x0: result.times[k], x1: result.times[k], y0: 0, y1: 1.02, line: { color: "#94a3b8", width: 1, dash: "dot" } }],
            }}
          />
        )}
        <div className="mt-2 flex flex-wrap gap-4 font-mono text-xs text-slate-400">
          <span>open {result?.mean_strehl_open.toFixed(4)}</span>
          <span className="text-accent-soft">closed {result?.mean_strehl_closed.toFixed(4)}</span>
          <span className="text-violet-300">predictive {result?.mean_strehl_pred.toFixed(4)}</span>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Note: in this zero-lag model the AR(1) predictor tracks but does not beat the integrator —
          same reason LQG underperforms here (conservative tuning). Reported as-is, not hidden.
        </p>
      </Panel>
    </div>
  );
}

const selCls = "w-full rounded-md border border-white/15 bg-ink-700 px-2 py-1.5 text-sm text-slate-100";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block"><span className="mb-1 block text-xs uppercase tracking-wide text-slate-400">{label}</span>{children}</label>;
}

function Slider({ label, value, min, max, step, suffix = "", onChange }: {
  label: string; value: number; min: number; max: number; step: number; suffix?: string; onChange: (v: number) => void;
}) {
  return (
    <label className="block">
      <span className="mb-1 flex justify-between text-xs uppercase tracking-wide text-slate-400">
        <span>{label}</span><span className="font-mono text-accent-soft">{value}{suffix}</span>
      </span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} className="w-full accent-accent" />
    </label>
  );
}

function Skeleton({ h }: { h: number }) {
  return <div className="animate-pulse rounded-lg border border-white/10 bg-white/5" style={{ height: h }} />;
}

function line(x: number[], y: number[], name: string, color: string) {
  return { x, y, name, type: "scatter", mode: "lines", line: { color, width: 2 } };
}

function Surface({ data }: { data: number[][] }) {
  const z = data, n = z.length;
  const xx = Array.from({ length: n }, (_, i) => i / (n - 1) * 2 - 1);
  return (
    <Plot
      data={[{ z, x: xx, y: xx, type: "surface", colorscale: "Viridis", showscale: false }]}
      layout={{ height: 220, margin: { l: 0, r: 0, t: 0, b: 0 },
        scene: { xaxis: { title: "x" }, yaxis: { title: "y" }, zaxis: { title: "rad" },
          camera: { eye: { x: 1.5, y: 1.5, z: 1.1 } } } }}
    />
  );
}

function ActuatorMap({ dm, x, y, limit }: { dm: number[]; x: number[]; y: number[]; limit: number }) {
  return (
    <Plot
      data={[{
        x, y, mode: "markers", type: "scatter",
        marker: {
          size: 12, symbol: "hexagon",
          color: dm, colorscale: "RdBu", cmin: -limit, cmax: limit, showscale: true,
          colorbar: { title: "µm", thickness: 8, len: 0.8 },
          line: { color: "rgba(255,255,255,0.25)", width: 0.5 },
        },
        hovertemplate: "x=%{x:.2f} y=%{y:.2f}<br>stroke=%{marker.color:.3f} µm<extra></extra>",
      }]}
      layout={{ height: 220, xaxis: { title: "x", range: [-1.1, 1.1], scaleanchor: "y" },
        yaxis: { title: "y", range: [-1.1, 1.1] },
        shapes: [{ type: "circle", x0: -1, y0: -1, x1: 1, y1: 1, line: { color: "rgba(255,255,255,0.2)" } }] }}
    />
  );
}