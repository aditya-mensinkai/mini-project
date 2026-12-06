import { useEffect } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { Layout } from "./components/Layout";
import { useUI } from "./state/ui";
import { api } from "./lib/api";
import { Overview } from "./pages/Overview";
import { Dashboard } from "./pages/Dashboard";
import { Benchmark } from "./pages/Benchmark";
import { Controllers } from "./pages/Controllers";
import { Speed } from "./pages/Speed";
import { Turbulence } from "./pages/Turbulence";
import { RealData } from "./pages/RealData";
import { Theory } from "./pages/Theory";
import { About } from "./pages/About";

export function App() {
  const { setDemo } = useUI();

  // Probe the backend once; if it is down, flip to demo mode so the demo
  // never breaks in front of judges.
  useEffect(() => {
    api.health().then(() => setDemo(false)).catch(() => setDemo(true));
  }, [setDemo]);

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Overview />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/benchmark" element={<Benchmark />} />
        <Route path="/controllers" element={<Controllers />} />
        <Route path="/speed" element={<Speed />} />
        <Route path="/turbulence" element={<Turbulence />} />
        <Route path="/real" element={<RealData />} />
        <Route path="/theory" element={<Theory />} />
        <Route path="/about" element={<About />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}