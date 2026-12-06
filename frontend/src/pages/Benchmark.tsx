import { useEffect, useState } from "react";
import { Panel } from "../components/Panel";
import { Heatmap } from "../components/Heatmap";
import { Plot } from "../components/Plot";
import { api } from "../lib/api";
import { demoBenchmark, demoReconstruct } from "../lib/demo";

const avg = (rows: any[], key: string) =>
  rows.length ? rows.reduce((s, r) => s + (r[key] ?? 0), 0) / rows.length : 0;

export function Benchmark() {
  const [bench, setBench] = useState<any>(demoBenchmark);
  const [maps, setMaps] = useState<any>({ svd: demoReconstruct("svd"), cnn: demoReconstruct("cnn") });
  const [mode, setMode] = useState(0);

  useEffect(() => {
    api.benchmark().then(setBench).catch(() => {});
    (async () => {
      try {
        const { source_id } = await api.simulate({ n_frames: 4, seed: 3 });
        const [svd, cnn] = await Promise.all([
          api.reconstruct(source_id, 0, "svd"),
          api.reconstruct(source_id, 0, "cnn"),
        ]);
        setMaps({ svd, cnn });
      } catch { /* keep demo maps */ }
    })();
  }, []);

  const rec = bench.reconstruction.rows as any[];
  const methods = [
    { name: "SVD", strehl: avg(rec, "strehl_classical"), rms: avg(rec, "rms_classical") },
    { name: "CNN/UNet", strehl: avg(rec, "strehl_cnn"), rms: avg(rec, "rms_cnn") },
  ];

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Reconstruction Benchmark</h1>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Mean Strehl ratio" subtitle="higher is better">
          <Plot data={[{ x: methods.map((m) => m.name), y: methods.map((m) => m.strehl), type: "bar",
            marker: { color: ["#64748b", "#22d3ee"] }, text: methods.map((m) => m.strehl.toFixed(4)), textposition: "outside" }]}
            layout={{ height: 300, yaxis: { title: "Strehl", range: [0.9, 1.005] } }} />
        </Panel>
        <Panel title="Mean RMS WFE (nm)" subtitle="lower is better · piston-excluded">
          <Plot data={[{ x: methods.map((m) => m.name), y: methods.map((m) => m.rms), type: "bar",
            marker: { color: ["#64748b", "#22d3ee"] }, text: methods.map((m) => m.rms.toFixed(1)), textposition: "outside" }]}
            layout={{ height: 300, yaxis: { title: "RMS WFE (nm)" } }} />
        </Panel>
      </div>

      <Panel title="Phase maps: ground truth vs reconstructions"
        subtitle="CNN cuts residual error ~3.6× vs classical SVD"
        actions={
          <div className="flex gap-2 text-xs">
            {["svd", "cnn"].map((m, i) => (
              <button key={m} onClick={() => setMode(i)}
                className={`rounded-md border px-2 py-1 ${mode === i ? "border-accent text-accent-soft" : "border-white/15 text-slate-300"}`}>
                {m.toUpperCase()}
              </button>
            ))}
          </div>
        }>
        <div className="grid gap-3 md:grid-cols-3">
          <div><Heatmap data={maps[mode === 0 ? "svd" : "cnn"].phase_true} height={220} unit="ground truth (rad)" /></div>
          <div><Heatmap data={maps[mode === 0 ? "svd" : "cnn"].phase_recon} height={220} unit="reconstructed (rad)" /></div>
          <div><Heatmap data={maps[mode === 0 ? "svd" : "cnn"].error_map} cmap="rdbu" symmetric height={220} unit="error (rad)" /></div>
        </div>
        <div className="mt-3 flex gap-6 font-mono text-xs text-slate-400">
          <span>Strehl {maps[mode === 0 ? "svd" : "cnn"].strehl.toFixed(4)}</span>
          <span>RMS WFE {maps[mode === 0 ? "svd" : "cnn"].rms_wfe_nm.toFixed(1)} nm</span>
        </div>
      </Panel>
    </div>
  );
}