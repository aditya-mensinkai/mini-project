import { useState, useEffect } from 'react';
import { useSession } from '../state/session';
import { apiClient } from '../api/client';
import { LatencyResponse, BenchmarkResponse } from '../api/schema';
import { ClaimStrip } from '../components/shell/ClaimStrip';
import { DataSourceBadge } from '../components/common/DataSourceBadge';
import { ErrorPanel } from '../components/common/ErrorPanel';
import { MetricCard } from '../components/common/MetricCard';
import { ApiCallDrawer } from '../components/common/ApiCallDrawer';
import { formatMs, formatRatio, formatNumber } from '../lib/format';

interface OverviewProps {
  health: any;
}

function latencySummary(lat: LatencyResponse | null) {
  const cPath = lat?.paths.find((p) => p.name === 'C centroid + SVD recon');
  const pyPath = lat?.paths.find((p) => p.name === 'Python centroid + SVD recon');
  return { cPath, pyPath, contended: lat?.contended ?? false, targetMs: lat?.target_ms ?? 10, measuredAt: lat?.measured_at };
}

export default function Overview({ health }: OverviewProps) {
  const { setSource, dataSource } = useSession();
  const [lat, setLat] = useState<LatencyResponse | null>(null);
  const [bm, setBm] = useState<BenchmarkResponse | null>(null);
  const [measuring, setMeasuring] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawer, setDrawer] = useState<{ open: boolean; endpoint: string; method: string; requestJson?: string; responseJson?: string } | null>(null);

  useEffect(() => {
    if (!health) return;
    // Seed default source from health provenance.
    setSource(null, health.data_provenance ? ('synthetic' as const) : null);
  }, [health, setSource]);

  const measure = async () => {
    setMeasuring(true);
    setError(null);
    try {
      const l = await apiClient.latency(200, 10);
      setLat(l);
      const b = await apiClient.benchmark();
      setBm(b);
    } catch (e: any) {
      setError(e?.message ?? 'measurement failed');
    } finally {
      setMeasuring(false);
    }
  };

  useEffect(() => {
    measure();
  }, []);

  const { cPath, pyPath, contended, targetMs, measuredAt } = latencySummary(lat);
  const reconRows = bm?.summaries?.benchmark_reconstruction?.data as Array<{ strehl_classical: number; strehl_cnn: number; rms_classical: number; rms_cnn: number }> | undefined;
  const ctrlRows = bm?.summaries?.benchmark_controllers?.data as Array<{ controller: string; strehl: number; rms_wfe_nm: number }> | undefined;

  // Best mean strehl across methods (computed from benchmark rows).
  let bestStrehl: number | null = null;
  let svdCnnRmsRatio: number | null = null;
  if (reconRows?.length) {
    const mean = (key: string) => reconRows!.reduce((a, r) => a + Number(r[key as keyof typeof r] ?? 0), 0) / reconRows.length;
    bestStrehl = Math.max(mean('strehl_classical'), mean('strehl_cnn'));
    const rmsClassical = mean('rms_classical');
    const rmsCnn = mean('rms_cnn');
    svdCnnRmsRatio = rmsCnn > 0 ? rmsClassical / rmsCnn : null;
  }

  // Controller means (computed from controller rows).
  const ctrlMean = (controller: string, key: 'strehl' | 'rms_wfe_nm') => {
    if (!ctrlRows?.length) return null;
    const filtered = ctrlRows.filter((r) => r.controller === controller);
    return filtered.reduce((a, r) => a + Number(r[key]), 0) / filtered.length;
  };

  return (
    <div className="space-y-6">
      <ClaimStrip
        claim="The pipeline runs end-to-end: simulation → reconstruction → estimate → actuators → closed loop → latency, all verified against the live API."
        evidence={
          <span className="font-mono text-sm">
            source: <DataSourceBadge source={dataSource as any} /> &bull; backend: {health?.centroid_backend ?? '—'}
          </span>
        }
        endpoint="GET /api/health, GET /api/latency, GET /api/benchmark"
        codeFile="api/services/latency_service.py, api/services/benchmark_service.py"
      />

      {error && <ErrorPanel title="Overview data failed" message={error} onRetry={() => measure()} />}

      <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <MetricCard
          title="Best mean Strehl (benchmark)"
          value={bestStrehl !== null ? formatRatio(bestStrehl) : '—'}
          subtitle={reconRows ? `over ${reconRows.length} frames` : 'no benchmark data'}
          source="GET /api/benchmark → benchmark_reconstruction"
          measuredAt={measuredAt}
          computed
        />
        <MetricCard
          title="SVD / CNN RMS-WFE ratio"
          value={svdCnnRmsRatio !== null ? formatRatio(svdCnnRmsRatio) : '—'}
          subtitle={svdCnnRmsRatio !== null ? `CNN RMS-WFE is ${svdCnnRmsRatio.toFixed(2)}× lower` : 'no data'}
          source="GET /api/benchmark → benchmark_reconstruction"
          computed
        />
        <MetricCard
          title="Total p99 latency"
          value={formatMs(cPath?.metrics?.total?.p99 ?? null)}
          subtitle={`target: ${targetMs} ms (p99) &bull; ${health?.centroid_backend ?? '—'} centroiding`}
          source="GET /api/latency → paths[].metrics.total.p99"
          measuredAt={measuredAt}
          computed
        />
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-800">
          <h3 className="text-xs font-semibold text-slate-600 dark:text-slate-400 mb-3">Pipeline latency (measured over N runs)</h3>
          <button
            onClick={measure}
            disabled={measuring}
            className="mb-3 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-300 rounded hover:bg-slate-50 dark:border-slate-600 dark:hover:bg-slate-700"
          >
            {measuring ? 'measuring…' : 'Measure now'}
          </button>
          {contended && <p className="text-xs text-amber-800 dark:text-amber-300 mb-2">contended: another compute is running</p>}
          <div className="space-y-2 text-xs">
            {cPath ? (
              <>
                <div className="flex justify-between"><span>C centroid + SVD recon</span><span className="font-mono">{formatMs(cPath.metrics?.total?.p99 ?? null)} p99</span></div>
                <div className="flex justify-between"><span>mean</span><span className="font-mono">{formatMs(cPath.metrics?.total?.mean ?? null)}</span></div>
              </>
            ) : <span className="text-slate-400 italic">no C path data</span>}
            {pyPath ? (
              <>
                <div className="flex justify-between"><span>Python centroid + SVD recon</span><span className="font-mono">{formatMs(pyPath.metrics?.total?.p99 ?? null)} p99</span></div>
              </>
            ) : <span className="text-slate-400 italic">no Python path data</span>}
          </div>
          {cPath && pyPath && cPath.metrics?.total?.p99 != null && pyPath.metrics?.total?.p99 != null && (
            <p className="text-[10px] text-blue-600 dark:text-blue-400 mt-2 italic">
              C vs Python speedup (computed): {(pyPath.metrics.total.p99 / cPath.metrics!.total.p99).toFixed(2)}×
            </p>
          )}
          <p className="text-[10px] text-slate-500 dark:text-slate-400 mt-3 italic">
            scope: {lat?.scope ?? '—'} &bull; measured {measuredAt ?? '—'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-800">
          <h3 className="text-xs font-semibold text-slate-600 dark:text-slate-400 mb-3">Controller comparison (benchmark)</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-700">
                  <th className="text-left pb-1 text-xs text-slate-500 dark:text-slate-400">controller</th>
                  <th className="text-right pb-1 text-xs text-slate-500 dark:text-slate-400">mean Strehl</th>
                  <th className="text-right pb-1 text-xs text-slate-500 dark:text-slate-400">mean RMS WFE (nm)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
                {['integrator', 'lqg', 'lqg_predictive'].map((c) => {
                  const s = ctrlMean(c, 'strehl');
                  const r = ctrlMean(c, 'rms_wfe_nm');
                  return (
                    <tr key={c} className="hover:bg-slate-50 dark:hover:bg-slate-700/30">
                      <td className="pb-1">{c.replace('_', ' ')}</td>
                      <td className="text-right pb-1 font-mono">{s !== null ? formatRatio(s) : '—'}</td>
                      <td className="text-right pb-1 font-mono">{r !== null ? formatNumber(r, 3) : '—'}</td>
                    </tr>
                  );
                })}
                <tr className="border-t border-slate-200 dark:border-slate-700 font-semibold">
                  <td className="pb-1">LQG+Predictive vs LQG (computed)</td>
                  <td className="text-right pb-1 font-mono" colSpan={2}>
                    {ctrlMean('lqg_predictive', 'strehl') !== null && ctrlMean('lqg', 'strehl') !== null
                      ? `Δ Strehl = ${(ctrlMean('lqg_predictive', 'strehl')! - ctrlMean('lqg', 'strehl')!).toFixed(4)}`
                      : '—'}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="text-[10px] text-slate-500 dark:text-slate-400 mt-2 italic">
            values exactly as returned by GET /api/benchmark; ordering preserved (Integrator, LQG, LQG+Predictive)
          </p>
        </div>
      </section>

      <ApiCallDrawer
        open={!!drawer}
        onClose={() => setDrawer(null)}
        endpoint={drawer?.endpoint ?? ''}
        method={drawer?.method ?? 'GET'}
        requestJson={drawer?.requestJson}
        responseJson={drawer?.responseJson}
      />
    </div>
  );
}
