// Formatting + perceptual colormaps for canvas heatmaps.

export const fmt = (n: number | undefined | null, d = 3): string =>
  n === undefined || n === null || Number.isNaN(n) ? "—" : n.toFixed(d);

export const pct = (n: number, d = 1): string => `${(n * 100).toFixed(d)}%`;

// Viridis control points (perceptually uniform, dark→light).
const VIRIDIS: [number, number, number][] = [
  [68, 1, 84], [72, 40, 120], [62, 74, 137], [49, 104, 142], [38, 130, 142],
  [31, 158, 137], [53, 183, 121], [109, 205, 89], [180, 222, 44], [253, 231, 37],
];
// Diverging blue→white→red for signed residual/error maps.
const RDBU: [number, number, number][] = [
  [49, 54, 149], [69, 117, 180], [171, 217, 233], [255, 255, 191],
  [253, 174, 97], [244, 109, 67], [165, 0, 38],
];

function sample(stops: [number, number, number][], t: number): [number, number, number] {
  const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
  const i = Math.floor(x);
  const f = x - i;
  const a = stops[i];
  const b = stops[Math.min(stops.length - 1, i + 1)];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

export type ColorMap = "viridis" | "rdbu";

export function mapColor(v: number, vmin: number, vmax: number, cmap: ColorMap = "viridis"): [number, number, number] {
  const t = vmax === vmin ? 0.5 : (v - vmin) / (vmax - vmin);
  return sample(cmap === "viridis" ? VIRIDIS : RDBU, t);
}

export function rgba(v: number, vmin: number, vmax: number, cmap: ColorMap = "viridis", a = 255): string {
  const [r, g, b] = mapColor(v, vmin, vmax, cmap);
  return `rgba(${r | 0},${g | 0},${b | 0},${a / 255})`;
}

export function extent(arr: number[][]): [number, number] {
  let lo = Infinity, hi = -Infinity;
  for (const row of arr) for (const v of row) { if (v < lo) lo = v; if (v > hi) hi = v; }
  return [lo, hi];
}