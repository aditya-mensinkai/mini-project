import { useState } from "react";
import { motion } from "framer-motion";
import { Math } from "./Math";

interface Node {
  id: string; label: string; icon: string; file: string;
  plain: string; eli: string; eq: string;
}

const NODES: Node[] = [
  { id: "wfs", label: "SH-WFS Frames", icon: "▦", file: "sim/shwfs.py",
    plain: "A lenslet array breaks the incoming light into 10×10 patches; each patch forms a spot whose position encodes the local tilt of the wavefront.",
    eli: "Think of a fly's eye: 100 little lenses each 'look' at one patch of sky and report which way the light is leaning.",
    eq: "s_x^{(i)} = \\frac{1}{|\\mathcal{A}_i|}\\iint_{\\mathcal{A}_i} \\frac{\\partial \\phi}{\\partial x}\\,dx\\,dy" },
  { id: "cog", label: "Centroiding", icon: "◎", file: "data/load_real_frames.py",
    plain: "For every spot we compute its centre of gravity; the offset from the flat reference gives the measured slope. Runs in a C extension for speed.",
    eli: "Find the 'weight centre' of each blob of light — if it drifts sideways, the wavefront is tilted there.",
    eq: "c_x = \\frac{\\sum I'(r,c)\\,c}{\\sum I'(r,c)}" },
  { id: "recon", label: "Reconstruction", icon: "∿", file: "reconstruction/classical.py",
    plain: "Slopes are inverted into Zernike coefficients. SVD is classical; MMSE adds a turbulence prior; the CNN/UNet learns the inverse from data.",
    eli: "Puzzle-solving in reverse: given the tilts, reconstruct the whole bumpy wavefront — either with textbook math or a trained neural net.",
    eq: "\\hat{\\mathbf{a}} = \\mathbf{D}^{+}\\mathbf{s}" },
  { id: "dm", label: "DM Commands", icon: "⊕", file: "actuator/dm_command.py",
    plain: "We project the conjugate phase onto 127 actuators (hexagonal layout), clip to the 5 µm stroke, and output commands in micrometres.",
    eli: "127 tiny pistons push on a mirror to create the exact opposite bump, cancelling the distortion.",
    eq: "\\mathbf{v} = -\\tfrac{1}{2}\\mathbf{H}^{+}\\phi_{\\text{meas}}" },
  { id: "strehl", label: "Corrected Wavefront", icon: "★", file: "sim/phase_screen.py",
    plain: "The residual wavefront gives the Strehl ratio — how close the corrected image is to a perfect, diffraction-limited point.",
    eli: "Score out of 1: how sharp the star looks after correction. 1.0 = perfect.",
    eq: "\\mathcal{S} \\approx e^{-\\sigma_\\phi^2}" },
];

export function PipelineFlow() {
  const [sel, setSel] = useState<Node>(NODES[0]);
  const [eli, setEli] = useState(false);

  return (
    <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
      <div className="flex flex-wrap items-stretch gap-2">
        {NODES.map((n, i) => (
          <div key={n.id} className="flex items-center gap-2">
            <motion.button
              whileHover={{ y: -3 }}
              onClick={() => setSel(n)}
              className={`glass flex w-[120px] flex-col items-center px-3 py-4 text-center transition ${sel.id === n.id ? "ring-2 ring-accent shadow-glow" : "hover:ring-1 hover:ring-white/20"}`}
            >
              <span className="text-2xl text-accent-soft">{n.icon}</span>
              <span className="mt-2 text-xs font-medium text-slate-200">{n.label}</span>
            </motion.button>
            {i < NODES.length - 1 && <span className="text-accent/60">→</span>}
          </div>
        ))}
      </div>

      <aside className="glass p-4">
        <div className="mb-2 flex items-center justify-between">
          <h4 className="text-sm font-semibold text-accent-soft">{sel.label}</h4>
          <button onClick={() => setEli((v) => !v)}
            className="rounded-full border border-white/15 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-white/5">
            {eli ? "Technical" : "Explain like I'm new"}
          </button>
        </div>
        <p className="text-sm leading-relaxed text-slate-300">{eli ? sel.eli : sel.plain}</p>
        <div className="mt-3 overflow-x-auto rounded-lg border border-white/10 bg-black/20 p-3">
          <Math tex={sel.eq} block />
        </div>
        <div className="mt-3 font-mono text-[11px] text-slate-500">source · {sel.file}</div>
      </aside>
    </div>
  );
}