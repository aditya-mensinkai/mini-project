import { useState } from "react";
import { Math } from "../components/Math";

const SECTIONS = [
  { id: "slope", title: "Wavefront sensing — slope measurement",
    file: "sim/shwfs.py",
    plain: "Each lenslet averages the wavefront gradient over its patch. That average tilt is the measurement.",
    eq: "s_x^{(i)} = \\frac{1}{|\\mathcal{A}_i|}\\iint_{\\mathcal{A}_i} \\frac{\\partial \\phi}{\\partial x}\\,dx\\,dy" },
  { id: "cog", title: "Centroiding — centre of gravity",
    file: "data/load_real_frames.py",
    plain: "Background is subtracted, faint pixels are thresholded, then the intensity-weighted centroid gives the spot position.",
    eq: "c_x = \\frac{\\sum_{r,c} I'(r,c)\\cdot c}{\\sum_{r,c} I'(r,c)}" },
  { id: "svd", title: "Modal reconstruction — SVD",
    file: "reconstruction/classical.py",
    plain: "Express the wavefront as Zernike modes; invert the slope→mode matrix with a truncated SVD pseudo-inverse.",
    eq: "\\hat{\\mathbf{a}} = \\mathbf{D}^{+}\\mathbf{s},\\quad \\mathbf{D}^{+}=\\mathbf{V}\\,\\mathbf{S}_\\kappa^{-1}\\,\\mathbf{U}^\\top" },
  { id: "mmse", title: "MMSE reconstruction",
    file: "reconstruction/bayesian.py",
    plain: "Adds a Kolmogorov turbulence prior and noise model, giving a Bayes-optimal estimate.",
    eq: "\\hat{\\mathbf{s}} = \\mathbf{C}_\\phi \\mathbf{D}^\\top (\\mathbf{D}\\mathbf{C}_\\phi\\mathbf{D}^\\top + \\mathbf{C}_n)^{-1}\\mathbf{m}" },
  { id: "noll", title: "Zernike / Noll variance",
    file: "reconstruction/zernike.py",
    plain: "Under Kolmogorov turbulence, each Zernike mode's variance scales with (D/r₀)^(5/3) — the basis of r₀ estimation.",
    eq: "\\sigma_j^2 = c_j\\left(\\frac{D}{r_0}\\right)^{5/3}" },
  { id: "r0", title: "Fried parameter r₀ estimator",
    file: "temporal/turbulence_param.py",
    plain: "Fit the measured per-mode variances to the Noll law (modes ≥ 4) and solve for r₀.",
    eq: "\\hat{r}_0 = \\exp\\!\\left(-\\frac{3}{5}\\frac{1}{J-3}\\sum_{j=4}^{J}\\log\\frac{\\sigma_j^2}{c_j D^{5/3}}\\right)" },
  { id: "tau0", title: "Coherence time τ₀",
    file: "profiling/temporal_psd.py",
    plain: "Fit the temporal power spectrum of each mode to a von Kármán knee; τ₀ is the median over higher-order modes.",
    eq: "\\tau_0 = 0.314\\,\\frac{r_0}{\\bar{v}}" },
  { id: "infl", title: "DM influence function",
    file: "actuator/influence_fn.py",
    plain: "Each actuator produces a Gaussian bump; their sum is the mirror surface, and the influence matrix maps commands to phase.",
    eq: "\\mathrm{IF}_k(x,y) = \\exp\\!\\left(\\frac{\\ln c_{coupling}}{\\delta^2}\\big[(x-x_k)^2+(y-y_k)^2\\big]\\right)" },
  { id: "lqg", title: "LQG control",
    file: "control/lqg.py",
    plain: "A Kalman filter estimates the modal state; an LQR controller picks the optimal actuator command.",
    eq: "\\hat{\\mathbf{a}}_{t|t} = \\hat{\\mathbf{a}}_{t|t-1} + \\mathbf{K}_t(\\mathbf{s}_t - \\mathbf{D}\\hat{\\mathbf{a}}_{t|t-1})" },
  { id: "strehl", title: "Strehl ratio (Maréchal)",
    file: "sim/phase_screen.py",
    plain: "For small residuals, image quality falls off exponentially with the variance of the residual phase.",
    eq: "\\mathcal{S} \\approx e^{-\\sigma_\\phi^2}" },
];

export function Theory() {
  const [open, setOpen] = useState<string | null>("slope");
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-semibold">Theory</h1>
      <p className="text-sm text-slate-400">The equations this pipeline is built on — each with a two-line plain-English summary and its source file.</p>
      {SECTIONS.map((s) => (
        <div key={s.id} className="glass overflow-hidden">
          <button onClick={() => setOpen(open === s.id ? null : s.id)}
            className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-white/5">
            <span className="text-sm font-medium text-slate-200">{s.title}</span>
            <span className="text-accent-soft">{open === s.id ? "−" : "+"}</span>
          </button>
          {open === s.id && (
            <div className="border-t border-white/10 px-4 py-3">
              <p className="text-sm text-slate-300">{s.plain}</p>
              <div className="mt-2 overflow-x-auto rounded-lg border border-white/10 bg-black/20 p-3">
                <Math tex={s.eq} block />
              </div>
              <div className="mt-2 font-mono text-[11px] text-slate-500">source · {s.file}</div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}