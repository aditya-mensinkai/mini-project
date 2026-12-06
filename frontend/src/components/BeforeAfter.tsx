import { useState } from "react";
import { Heatmap } from "./Heatmap";

// Drag/slide to reveal the corrected wavefront over the distorted one.
export function BeforeAfter({ before, after, height = 300 }: { before: number[][]; after: number[][]; height?: number }) {
  const [p, setP] = useState(50);
  return (
    <div className="relative select-none">
      <div className="absolute inset-0"><Heatmap data={after} cmap="viridis" height={height} unit="corrected — residual RMSE" /></div>
      <div className="absolute inset-0 overflow-hidden" style={{ clipPath: `inset(0 ${100 - p}% 0 0)` }}>
        <Heatmap data={before} cmap="viridis" height={height} unit="" />
      </div>
      <div className="pointer-events-none absolute top-0 h-full border-l-2 border-accent shadow-glow" style={{ left: `${p}%` }} />
      <div className="absolute inset-x-2 bottom-10 top-0 pointer-events-none" />
      <input
        aria-label="Reveal corrected wavefront"
        type="range" min={0} max={100} value={p}
        onChange={(e) => setP(+e.target.value)}
        className="absolute -bottom-1 left-0 w-full accent-accent"
      />
      <div className="mt-1 flex justify-between font-mono text-[11px] text-slate-400">
        <span>◀ distorted (before)</span><span>corrected (after) ▶</span>
      </div>
    </div>
  );
}