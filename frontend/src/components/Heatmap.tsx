import { useEffect, useRef } from "react";
import { mapColor, extent, type ColorMap } from "../lib/format";

interface Props {
  data: number[][];
  cmap?: ColorMap;
  symmetric?: boolean;   // centre the color scale on 0 (for signed maps)
  circular?: boolean;    // mask outside the unit circle
  height?: number;
  unit?: string;
  range?: [number, number];  // fixed colour scale, to compare two maps on one scale
}

// Canvas heatmap — cheap to redraw every animation frame.
export function Heatmap({ data, cmap = "viridis", symmetric = false, circular = true, height = 240, unit, range }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const cv = ref.current;
    if (!cv || !data?.length) return;
    const rows = data.length, cols = data[0].length;
    const W = 256;
    cv.width = W; cv.height = W;
    const ctx = cv.getContext("2d")!;
    let [lo, hi] = range ?? extent(data);
    if (symmetric && !range) { const m = Math.max(Math.abs(lo), Math.abs(hi)); lo = -m; hi = m; }
    if (hi === lo) hi = lo + 1e-6;

    const img = ctx.createImageData(W, W);
    const sxr = cols / W, syr = rows / W;
    for (let py = 0; py < W; py++) {
      for (let px = 0; px < W; px++) {
        const v = data[Math.min(rows - 1, (py * syr) | 0)][Math.min(cols - 1, (px * sxr) | 0)];
        // data row 0 is the top of the physical grid; canvas y grows downward — keep as-is
        let masked = false;
        if (circular) {
          const u = (px / W - 0.5) * 2, w = (py / W - 0.5) * 2;
          masked = u * u + w * w > 1.0;
        }
        const idx = (py * W + px) * 4;
        if (masked) { img.data[idx + 3] = 0; continue; }
        const [r, g, b] = mapColor(v, lo, hi, cmap);
        img.data[idx] = r; img.data[idx + 1] = g; img.data[idx + 2] = b; img.data[idx + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
  }, [data, cmap, symmetric, circular, range]);

  return (
    <div className="w-full">
      <canvas ref={ref} style={{ height, width: "100%", imageRendering: "auto" }}
        className="rounded-lg border border-white/10" />
      {unit && <div className="mt-1 text-center font-mono text-[11px] text-slate-400">{unit}</div>}
    </div>
  );
}