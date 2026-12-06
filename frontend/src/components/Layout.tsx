import { NavLink, Outlet } from "react-router-dom";
import { useUI } from "../state/ui";

const NAV = [
  { to: "/", label: "Overview", k: "1" },
  { to: "/dashboard", label: "Live Dashboard", k: "2" },
  { to: "/benchmark", label: "Reconstruction", k: "3" },
  { to: "/controllers", label: "Controllers", k: "4" },
  { to: "/speed", label: "Speed", k: "5" },
  { to: "/turbulence", label: "Turbulence", k: "6" },
  { to: "/real", label: "Real Data", k: "7" },
  { to: "/theory", label: "Theory", k: "8" },
  { to: "/about", label: "About", k: "9" },
];

export function Layout() {
  const { dark, presentation, demo, toggleDark, togglePresentation } = useUI();

  return (
    <div className="starfield grid-backdrop relative min-h-screen bg-ink-900 text-slate-100">
      {!presentation && (
        <header className="sticky top-0 z-20 border-b border-white/10 bg-ink-900/70 backdrop-blur-lg">
          <div className="mx-auto flex max-w-[1500px] items-center gap-4 px-4 py-3">
            <div className="flex items-center gap-2">
              <span className="grid h-8 w-8 place-items-center rounded-full border border-accent/60 text-accent shadow-glow">◉</span>
              <div className="leading-tight">
                <div className="text-sm font-semibold">AO Mission Control</div>
                <div className="text-[11px] text-slate-400">SH-WFS pipeline · BAH2026 #9</div>
              </div>
            </div>

            <nav className="ml-4 hidden flex-1 flex-wrap items-center gap-1 lg:flex">
              {NAV.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === "/"}
                  className={({ isActive }) =>
                    `rounded-md px-2.5 py-1.5 text-[13px] transition ${isActive
                      ? "bg-accent/15 text-accent-soft shadow-glow"
                      : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>
                  {n.label}
                </NavLink>
              ))}
            </nav>

            <div className="ml-auto flex items-center gap-2">
              {demo && <span className="rounded-full border border-warn/50 bg-warn/10 px-2 py-0.5 font-mono text-[11px] text-warn-soft">DEMO</span>}
              <button onClick={togglePresentation} title="Presentation mode (F)"
                className="rounded-md border border-white/10 px-2 py-1 text-xs text-slate-300 hover:bg-white/5">⛶ Present</button>
              <button onClick={toggleDark} title="Toggle theme (T)"
                className="rounded-md border border-white/10 px-2 py-1 text-xs text-slate-300 hover:bg-white/5">{dark ? "☀" : "☾"}</button>
            </div>
          </div>
        </header>
      )}

      {presentation && (
        <button onClick={togglePresentation}
          className="fixed right-4 top-4 z-30 rounded-md border border-white/15 bg-ink-800/80 px-3 py-1.5 text-xs text-slate-300 backdrop-blur hover:bg-white/10">
          Exit presentation (F)
        </button>
      )}

      <main className={`relative z-10 mx-auto max-w-[1500px] px-4 ${presentation ? "py-4" : "py-6"}`}>
        <Outlet />
      </main>

      {!presentation && (
        <footer className="relative z-10 border-t border-white/10 px-4 py-6 text-center text-xs text-slate-500">
          Fork of <a className="text-accent-soft hover:underline" href="https://github.com/sciencebanda09/shwfs-ao-pipeline">shwfs-ao-pipeline</a> by Shashank Dev (MIT) · extended by Aditya Mensinkai ·
          {" "}<a className="text-accent-soft hover:underline" href="https://github.com/aditya-mensinkai/mini-project">GitHub</a>
        </footer>
      )}
    </div>
  );
}