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
  attribution: {
    upstream: "shwfs-ao-pipeline by Shashank Dev (MIT)",
    upstream_url: "https://github.com/sciencebanda09/shwfs-ao-pipeline",
    maintainer: "Aditya Mensinkai",
    repo_url: "https://github.com/aditya-mensinkai/mini-project",
  },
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

      <Panel title="Attribution">
        <p className="text-sm text-slate-300">
          This project is a fork of{" "}
          <a className="text-accent-soft hover:underline" href={about.attribution.upstream_url}>
            {about.attribution.upstream}
          </a>{" "}
          by Shashank Dev, released under the MIT License (original copyright retained). Extended and
          maintained by <b>{about.attribution.maintainer}</b>.
        </p>
        <a className="mt-3 inline-block rounded-lg border border-white/15 px-4 py-2 text-sm text-slate-200 hover:bg-white/5"
          href={about.attribution.repo_url}>
          View on GitHub →
        </a>
      </Panel>
    </div>
  );
}