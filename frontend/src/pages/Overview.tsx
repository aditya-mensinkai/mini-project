import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { MetricCard } from "../components/MetricCard";
import { BeforeAfter } from "../components/BeforeAfter";
import { PipelineFlow } from "../components/PipelineFlow";
import { Panel } from "../components/Panel";
import { demoClosedLoop } from "../lib/demo";

export function Overview() {
  const sample = demoClosedLoop(8).frames[3];

  return (
    <div className="space-y-10">
      {/* Hero */}
      <section className="grid items-center gap-8 pt-6 lg:grid-cols-2">
        <motion.div initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }}>
          <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-accent/40 bg-accent/10 px-3 py-1 text-xs text-accent-soft">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" /> Live AO pipeline · real embedded numerics
          </div>
          <h1 className="text-4xl font-bold leading-tight md:text-5xl">
            Adaptive Optics,<br />
            <span className="text-accent-soft">from photons to Strehl.</span>
          </h1>
          <p className="mt-4 max-w-xl text-slate-300">
            A complete Shack-Hartmann wavefront-sensing loop: centroid the spots, reconstruct the
            wavefront (SVD / MMSE / CNN), drive 127 deformable-mirror actuators, and watch the image
            sharpen — with turbulence profiling (SLODAR) and LSTM prediction.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/dashboard" className="rounded-lg bg-accent px-5 py-2.5 font-semibold text-ink-900 shadow-glow transition hover:bg-accent-soft">
              ▶ Launch live demo
            </Link>
            <a href="#how" className="rounded-lg border border-white/15 px-5 py-2.5 text-slate-200 transition hover:bg-white/5">
              How it works
            </a>
          </div>
        </motion.div>

        <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} className="glass p-4">
          <BeforeAfter before={sample.incoming} after={sample.residual} height={300} />
        </motion.div>
      </section>

      {/* KPIs */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <MetricCard label="Strehl (CNN)" value={0.9991} decimals={4} accent="cyan" hint="vs 0.9877 SVD" />
        <MetricCard label="RMS WFE" value={2.7} decimals={1} suffix=" nm" accent="cyan" hint="piston-excluded" />
        <MetricCard label="Error vs SVD" value={3.6} decimals={1} suffix="×" accent="amber" hint="lower RMS WFE" />
        <MetricCard label="Pipeline latency" value={0.3} decimals={1} suffix=" ms" accent="cyan" hint="33× under 10 ms target" />
        <MetricCard label="DM actuators" value={127} decimals={0} accent="plain" hint="hexagonal layout" />
        <MetricCard label="Zernike modes" value={36} decimals={0} accent="plain" hint="Noll ordering" />
      </section>

      {/* How it works */}
      <section id="how" className="space-y-4">
        <div>
          <h2 className="text-2xl font-semibold">How it works</h2>
          <p className="text-slate-400">Click any stage — toggle a plain-English explanation, see the governing equation and its source file.</p>
        </div>
        <PipelineFlow />
      </section>

      <Panel title="About this build" subtitle="What you're looking at">
        <p className="text-sm leading-relaxed text-slate-300">
          Every number on this site is produced by the repository's own Python pipeline — the same
          code that generated <code className="font-mono text-accent-soft">results/</code>. This web
          layer only drives it: it never re-implements the physics. Forked from{" "}
          <a className="text-accent-soft hover:underline" href="https://github.com/sciencebanda09/shwfs-ao-pipeline">shwfs-ao-pipeline</a> by Shashank Dev (MIT), extended by Aditya Mensinkai.
        </p>
      </Panel>
    </div>
  );
}