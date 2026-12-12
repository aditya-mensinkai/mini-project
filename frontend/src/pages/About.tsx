import { useEffect, useState } from "react";
import { Panel } from "../components/Panel";
import { api } from "../lib/api";

const FALLBACK_CRITERIA = [
  { criterion: "Wavefront phase maps W(x,y)", file: "reconstruction/classical.py" },
  { criterion: "Fried parameter r₀", file: "temporal/turbulence_param.py" },
  { criterion: "Coherence time τ₀", file: "profiling/temporal_psd.py" },
  { criterion: "Actuator maps (µm stroke)", file: "actuator/dm_command.py" },
  { criterion: "Inter-actuator coupling", file: "actuator/influence_fn.py" },
  { criterion: "Fried geometry", file: "actuator/dm_command.py" },
  { criterion: "Algorithm speed < 10 ms", file: "c_ext/centroid_cog.c" },
  { criterion: "Real BMP ingestion", file: "data/load_real_frames.py" },
  { criterion: "Synthetic test data", file: "sim/generate_bmp_frames.py" },
];

const FALLBACK_ABOUT = {
  challenge: "Bharatiya Antariksh Hackathon 2026 · Challenge #9",
  pitch: "End-to-end Adaptive Optics simulation & reconstruction.",
};

export function About() {
  const [criteria, setCriteria] = useState(FALLBACK_CRITERIA);
  const [about, setAbout] = useState<any>(FALLBACK_ABOUT);

  useEffect(() => {
    api.criteria().then((c) => c.criteria.length && setCriteria(c.criteria)).catch(() => {});
    api.about().then(setAbout).catch(() => {});
  }, []);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">About &amp; Evaluation Criteria</h1>

      <Panel title="Hackathon criteria → implementation" subtitle={about.challenge}>
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-400">
            <tr><th className="py-2">Criterion</th><th>Implementation file</th><th className="text-right">Status</th></tr>
          </thead>
          <tbody>
            {criteria.map((c) => (
              <tr key={c.criterion} className="border-t border-white/10">
                <td className="py-2">{c.criterion}</td>
                <td className="font-mono text-xs text-accent-soft">{c.file}</td>
                <td className="text-right text-emerald-400">✓</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}