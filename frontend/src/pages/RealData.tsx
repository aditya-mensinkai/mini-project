import { useState } from "react";
import { Panel } from "../components/Panel";
import { Heatmap } from "../components/Heatmap";
import { api } from "../lib/api";
import { demoReconstruct } from "../lib/demo";

export function RealData() {
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  async function runSample() {
    setBusy(true); setErr(null);
    try {
      setRes(await api.realSample());
    } catch {
      setErr("Backend unavailable — showing demo reconstruction.");
      setRes({ phase_maps: [demoReconstruct("svd").phase_recon], actuator_um: [new Array(127).fill(1.2)],
        act_x: [], act_y: [], r0_m: 0.534, tau0_s: 0.0358, wind_speed_ms: 9.4, n_frames: 1, stroke_limit_um: 5 });
    } finally { setBusy(false); }
  }

  async function onFiles(files: FileList | null) {
    if (!files || !files.length) return;
    setBusy(true); setErr(null);
    try { setRes(await api.realProcess(files)); }
    catch (e: any) { setErr(e.message || "upload failed"); }
    finally { setBusy(false); }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Real Data Ingestion</h1>
      <p className="text-sm text-slate-400">Drop Shack-Hartmann BMP frames (plus optional flat reference). The same real pipeline reconstructs wavefronts, actuator maps and turbulence parameters.</p>

      <Panel>
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); onFiles(e.dataTransfer.files); }}
          className={`grid place-items-center rounded-xl border-2 border-dashed p-10 text-center transition ${drag ? "border-accent bg-accent/5" : "border-white/15"}`}
        >
          <div className="text-4xl text-accent-soft">⬆</div>
          <p className="mt-2 text-sm text-slate-300">Drag &amp; drop <b>.bmp</b> frames here</p>
          <label className="mt-3 cursor-pointer rounded-lg border border-white/15 px-4 py-2 text-sm hover:bg-white/5">
            Browse files
            <input type="file" multiple accept=".bmp" className="hidden" onChange={(e) => onFiles(e.target.files)} />
          </label>
          <button onClick={runSample} disabled={busy}
            className="mt-3 rounded-lg bg-accent/15 px-4 py-2 text-sm text-accent-soft ring-1 ring-accent/40 hover:bg-accent/25 disabled:opacity-50">
            {busy ? "Processing…" : "Use sample synthetic frames"}
          </button>
        </div>
        {err && <p className="mt-2 text-xs text-warn-soft">{err}</p>}
      </Panel>

      {res && (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Panel title="Estimated r₀"><div className="font-mono text-2xl text-accent-soft">{res.r0_m.toFixed(4)} m</div></Panel>
            <Panel title="Estimated τ₀"><div className="font-mono text-2xl text-violet-300">{(res.tau0_s * 1000).toFixed(2)} ms</div></Panel>
            <Panel title="Wind speed"><div className="font-mono text-2xl text-warn-soft">{res.wind_speed_ms.toFixed(2)} m/s</div></Panel>
          </div>

          <Panel title="Reconstructed phase maps" subtitle={`${res.n_frames} frame(s) processed`}>
            <div className="grid gap-3 md:grid-cols-4">
              {res.phase_maps.map((p: number[][], i: number) => (
                <Heatmap key={i} data={p} height={180} unit={`frame ${i} (rad)`} />
              ))}
            </div>
          </Panel>

          <Panel title="Actuator map (µm stroke)" subtitle={`limit ±${res.stroke_limit_um}`}>
            <div className="font-mono text-xs text-slate-400">
              {res.n_actuators ?? res.actuator_um[0].length} actuators · max |stroke| {Math.max(...res.actuator_um[0].map(Math.abs)).toFixed(3)} µm
            </div>
          </Panel>

          <Panel title="Download results">
            <div className="flex gap-3">
              <button onClick={() => downloadJSON(res, "ao_real_results.json")}
                className="rounded-lg border border-white/15 px-4 py-2 text-sm hover:bg-white/5">Download JSON</button>
              <button onClick={() => downloadCSV(res.actuator_um[0])}
                className="rounded-lg border border-white/15 px-4 py-2 text-sm hover:bg-white/5">Download actuator CSV</button>
            </div>
          </Panel>
        </>
      )}

      <Panel title="Note on r₀" className="border-warn/40">
        <p className="text-sm text-slate-300">
          r₀ ≈ <b className="text-warn-soft">0.534 m</b> here is <i>estimated</i> from a separate synthetic-BMP run,
          versus the configured <b>0.15 m</b> used for the training/benchmark datasets. Two different runs, not a contradiction.
        </p>
      </Panel>
    </div>
  );
}

function downloadJSON(o: any, name: string) {
  const blob = new Blob([JSON.stringify(o, null, 2)], { type: "application/json" });
  trigger(blob, name);
}
function downloadCSV(col: number[]) {
  const blob = new Blob(["actuator_index,stroke_um\n" + col.map((v, i) => `${i},${v}`).join("\n")], { type: "text/csv" });
  trigger(blob, "actuator_strokes.csv");
}
function trigger(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  URL.revokeObjectURL(url);
}