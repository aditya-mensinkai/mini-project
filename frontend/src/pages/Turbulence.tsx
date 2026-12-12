import { useEffect, useState } from "react";
import { Panel } from "../components/Panel";
import { Plot } from "../components/Plot";
import { api, type Slodar, type Estimate } from "../lib/api";
import { demoSlodar, demoEstimate } from "../lib/demo";
import { useUI } from "../state/ui";

export function Turbulence() {
  const [slodar, setSlodar] = useState<Slodar>(demoSlodar);
  const [est, setEst] = useState<Estimate>(demoEstimate);
  const { setDemo } = useUI();

  useEffect(() => {
    (async () => {
      try {
        const [sl, { source_id }] = await Promise.all([
          api.slodar(), api.simulate({ n_frames: 40, seed: 5 }),
        ]);
        setEst(await api.estimate(source_id));
        setSlodar(sl);
        setDemo(false);
      } catch { setDemo(true); }   // keep bundled demo values
    })();
  }, [setDemo]);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Turbulence Profiling</h1>

      <div className="grid gap-4 md:grid-cols-3">
        <Panel title="Fried parameter r₀">
          <Gauge value={est.r0_m} min={0} max={1} unit="m" color="#22d3ee" />
          <p className="mt-1 text-xs text-slate-400">Larger r₀ = weaker turbulence = sharper image.</p>
        </Panel>
        <Panel title="Coherence time τ₀">
          <Gauge value={est.tau0_s * 1000} min={0} max={100} unit="ms" color="#a78bfa" />
          <p className="mt-1 text-xs text-slate-400">How long the wavefront stays "frozen" — sets the control deadline.</p>
        </Panel>
        <Panel title="Greenwood frequency">
          <Gauge value={est.greenwood_freq_hz} min={0} max={100} unit="Hz" color="#f59e0b" />
          <p className="mt-1 text-xs text-slate-400">Control bandwidth needed to keep up with turbulence.</p>
        </Panel>
      </div>

      <Panel title="SLODAR Cn²(h) altitude profile" subtitle="turbulence strength per layer (3-layer model)">
        <Plot
          data={[{
            x: slodar.altitudes_m, y: slodar.cn2, type: "scatter", mode: "lines", fill: "tozeroy",
            name: "recovered", line: { color: "#22d3ee", width: 2 }, fillcolor: "rgba(34,211,238,0.15)",
          }, {
            x: slodar.true_altitudes_m, y: slodar.true_cn2, type: "scatter", mode: "markers",
            name: "ground truth", marker: { color: "#f59e0b", size: 10, symbol: "diamond" },
          }]}
          layout={{ height: 320, xaxis: { title: "altitude (m)" }, yaxis: { title: "normalised Cn²" } }}
        />
        <div className="mt-2 font-mono text-xs text-slate-400">
          recovery L2 error {slodar.l2_error.toFixed(3)} · layers ≈ {slodar.recovered_layer_altitudes.map((a) => Math.round(a)).join(", ")} m
        </div>
      </Panel>

      <Panel title="Note on r₀ values" className="border-warn/40">
        <p className="text-sm text-slate-300">
          The benchmark datasets use a configured <b>r₀ = 0.15 m</b>. The{" "}
          <b className="text-warn-soft">r₀ = 0.534 m</b> quoted in the README comes from a separate
          synthetic-BMP ingestion run with different turbulence settings — it is an <i>estimated</i>{" "}
          value, not a contradiction. Both are surfaced here rather than averaged into one number.
        </p>
      </Panel>
    </div>
  );
}

function Gauge({ value, min, max, unit, color }: { value: number; min: number; max: number; unit: string; color: string }) {
  return (
    <Plot
      data={[{ type: "indicator", mode: "gauge+number", value,
        number: { font: { color, size: 26 }, suffix: ` ${unit}` },
        gauge: { axis: { range: [min, max], tickcolor: "#64748b" },
          bar: { color }, bgcolor: "rgba(255,255,255,0.04)",
          borderwidth: 0, steps: [{ range: [min, max], color: "rgba(255,255,255,0.02)" }] } } as any]}
      layout={{ height: 180, margin: { l: 20, r: 20, t: 10, b: 10 } }}
    />
  );
}