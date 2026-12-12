import { useMemo, useState } from "react";
import { Heatmap } from "./Heatmap";
import { extent } from "../lib/format";

// Drag/slide to reveal the corrected wavefront over the distorted one.
export function BeforeAfter({ before, after, height = 300 }: { before: number[][]; after: number[][]; height?: number }) {
  const [p, setP] = useState(50);
  // shared colour scale so the two maps are directly comparable
  const range = useMemo<[number, number]>(() => {
    const [blo, bhi] = extent(before), [alo, ahi] = extent(after);
    return [Math.min(blo, alo), Math.max(bhi, ahi)];
  }, [before, after]);
  return (
    <div className="select-none">
      <div className="relative w-full overflow-hidden rounded-lg" style={{ height }}>
        <div className="absolute inset-0"><Heatmap data={after} cmap="viridis" height={height} range={range} /></div>
        <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - p}% 0 0)` }}>
          <Heatmap data={before} cmap="viridis" height={height} range={range} />
        </div>
        <div className="pointer-events-none absolute top-0 h-full w-0.5 bg-accent shadow-glow" style={{ left: `calc(${p}% - 1px)` }} />
      </div>
      <input
        aria-label="Reveal corrected wavefront"
        type="range" min={0} max={100} value={p}
        onChange={(e) => setP(+e.target.value)}
        className="mt-2 w-full accent-accent"
      />
      <div className="flex justify-between font-mono text-[11px] text-slate-400">
        <span>◀ distorted wavefront (before)</span><span>corrected wavefront (after) ▶</span>
      </div>
    </div>
  );
}
