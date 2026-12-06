import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";

interface Props {
  label: string;
  value: number;
  decimals?: number;
  suffix?: string;
  prefix?: string;
  accent?: "cyan" | "amber" | "plain";
  hint?: string;
}

// Count-up KPI card. Animates from 0 to value once in view.
export function MetricCard({ label, value, decimals = 3, suffix = "", prefix = "", accent = "cyan", hint }: Props) {
  const [shown, setShown] = useState(0);
  const ref = useRef<HTMLDivElement>(null);
  const started = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const obs = new IntersectionObserver(([e]) => {
      if (e.isIntersecting && !started.current) {
        started.current = true;
        const t0 = performance.now();
        const dur = 1100;
        const tick = (t: number) => {
          const p = Math.min(1, (t - t0) / dur);
          const eased = 1 - Math.pow(1 - p, 3);
          setShown(value * eased);
          if (p < 1) requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      }
    }, { threshold: 0.3 });
    obs.observe(el);
    return () => obs.disconnect();
  }, [value]);

  const color = accent === "amber" ? "text-warn-soft" : accent === "cyan" ? "text-accent-soft" : "text-slate-100";
  const glow = accent === "cyan" ? "shadow-glow" : accent === "amber" ? "shadow-glow-amber" : "";

  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 12 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true }}
      className={`glass p-5 ${glow}`}
    >
      <div className="text-xs uppercase tracking-widest text-slate-400">{label}</div>
      <div className={`mt-2 font-mono text-3xl font-bold ${color}`}>
        {prefix}{shown.toFixed(decimals)}{suffix}
      </div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </motion.div>
  );
}