import { Panel } from "../components/Panel";
import { Plot } from "../components/Plot";

const STAGES = [
  { name: "Centroiding (Python CoG)", ms: 8.0, color: "#f59e0b" },
  { name: "Centroiding (C extension)", ms: 0.1, color: "#22d3ee" },
  { name: "Reconstruction (NumPy SVD)", ms: 0.1, color: "#a78bfa" },
  { name: "Actuator commands", ms: 0.1, color: "#34d399" },
];
const TARGET = 10;

export function Speed() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <h1 className="text-2xl font-semibold">Speed / Latency</h1>
        <span className="rounded-lg border border-accent/40 bg-accent/10 px-3 py-1 font-mono text-accent-soft shadow-glow">
          0.3 ms total · 33× under the 10 ms budget
        </span>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <Panel title="Per-stage latency" subtitle="log scale · vertical line = 10 ms target">
          <Plot
            data={[{
              x: STAGES.map((s) => s.ms), y: STAGES.map((s) => s.name), type: "bar", orientation: "h",
              marker: { color: STAGES.map((s) => s.color) },
              text: STAGES.map((s) => `${s.ms} ms`), textposition: "outside",
            }]}
            layout={{ height: 300, margin: { l: 180, r: 40, t: 20, b: 40 },
              xaxis: { title: "milliseconds (log)", type: "log", range: [-1.2, 1.3] },
              yaxis: { autorange: "reversed" },
              shapes: [{ type: "line", x0: TARGET, x1: TARGET, y0: -0.5, y1: STAGES.length - 0.5,
                line: { color: "#f59e0b", width: 2, dash: "dash" } }],
              annotations: [{ x: Math.log10(TARGET), y: -0.5, text: "10 ms target", showarrow: false, font: { color: "#fbbf24" } }],
            }}
          />
        </Panel>

        <Panel title="Why it's fast">
          <ul className="space-y-3 text-sm text-slate-300">
            <li><b className="text-accent-soft">C centroiding.</b> The centre-of-gravity loop is the hot path; moving it to a C extension cuts ~8 ms → ~0.1 ms.</li>
            <li><b className="text-accent-soft">Precomputed inverse.</b> The SVD pseudo-inverse is built once, so each frame is a single matrix–vector product.</li>
            <li><b className="text-accent-soft">Batched paths.</b> Batch reconstruction/DM commands vectorise across frames for offline runs.</li>
            <li className="text-slate-400">Budget: 10 ms, to track τ₀ ≈ 5–20 ms. Achieved: 0.3 ms.</li>
          </ul>
        </Panel>
      </div>
    </div>
  );
}