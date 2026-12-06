import Plot from 'react-plotly.js';

type PlotlyData = any;

interface HeatmapProps {
  z: number[][];
  x?: number[];
  y?: number[];
  zmin?: number;
  zmax?: number;
  colorscale?: string[];
  showscale?: boolean;
  title?: string;
  xTitle?: string;
  yTitle?: string;
  className?: string;
}

const DIVERGING: string[] = [
  '#67001f', '#b2182b', '#d6604d', '#f4a582', '#fddbc7', '#f7f7f7',
  '#d1e5f0', '#92c5de', '#4393c3', '#2166ac', '#053061',
];

export function Heatmap({
  z,
  x,
  y,
  zmin,
  zmax,
  colorscale = DIVERGING,
  showscale = true,
  title,
  xTitle,
  yTitle,
  className,
}: HeatmapProps) {
  const data: PlotlyData[] = [
    {
      z,
      x,
      y,
      type: 'heatmap',
      colorscale,
      zmin,
      zmax,
      showscale,
      colorbar: showscale ? { title: { text: '' } } : undefined,
    },
  ];

  return (
    <div className={`rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 ${className ?? ''}`}>
      {title && <h3 className="text-xs font-semibold text-slate-600 dark:text-slate-400 px-3 py-2 border-b border-slate-200 dark:border-slate-700">{title}</h3>}
      <Plot
        data={data}
        layout={{
          margin: { l: 40, r: 20, t: 10, b: 40 },
          paper_bgcolor: 'rgba(0,0,0,0)',
          plot_bgcolor: 'rgba(0,0,0,0)',
          xaxis: { title: xTitle as any, showgrid: true, gridcolor: 'rgba(0,0,0,0.05)', zeroline: false },
          yaxis: { title: yTitle as any, showgrid: true, gridcolor: 'rgba(0,0,0,0.05)', zeroline: false, scaleanchor: 'x', scaleratio: 1 },
          showlegend: false,
        }}
        useResizeHandler
        style={{ width: '100%', height: 320 }}
        config={{ displayModeBar: false, responsive: true }}
      />
    </div>
  );
}
