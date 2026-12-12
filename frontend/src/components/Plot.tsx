import Plotly from "react-plotly.js";
import { useUI } from "../state/ui";

// Plotly wrapper with mission-control dark defaults applied to every chart.
export function Plot({ data, layout, config, style }: {
  data: any[]; layout?: any; config?: any; style?: any;
}) {
  const { dark } = useUI();
  const grid = dark ? "rgba(255,255,255,0.06)" : "rgba(15,23,42,0.08)";
  const font = dark ? "#cbd5e1" : "#334155";
  const merged = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: "JetBrains Mono, monospace", color: font, size: 11 },
    margin: { l: 48, r: 16, t: 32, b: 40 },
    xaxis: { gridcolor: grid, zerolinecolor: grid, ...(layout?.xaxis || {}) },
    yaxis: { gridcolor: grid, zerolinecolor: grid, ...(layout?.yaxis || {}) },
    legend: { orientation: "h", y: 1.12, x: 0 },
    ...layout,
  };
  // plotly.js 2.35 renders no title when an axis title is given as a bare string;
  // normalize to { text } so chart axis labels show up.
  for (const key of ["xaxis", "yaxis"] as const) {
    if (typeof merged[key]?.title === "string") merged[key] = { ...merged[key], title: { text: merged[key].title } };
  }
  return (
    <Plotly
      data={data}
      layout={merged}
      config={{ displayModeBar: false, responsive: true, ...config }}
      style={{ width: "100%", ...style }}
      useResizeHandler
    />
  );
}