import { useState, useEffect, Suspense, lazy } from "react";
import {
  Routes,
  Route,
  Navigate,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { useSession, type TabKey } from "./state/session";
import { apiClient } from "./api/client";
import { Header } from "./components/shell/Header";
import { Nav } from "./components/shell/Nav";
import { Footer } from "./components/shell/Footer";
import { ErrorPanel } from "./components/common/ErrorPanel";

type TabProps = { health: any };

const Overview = lazy(() => import("./tabs/Overview")) as React.FC<TabProps>;
const InputSensor = lazy(
  () => import("./tabs/InputSensor"),
) as React.FC<TabProps>;
const Wavefront = lazy(() => import("./tabs/Wavefront")) as React.FC<TabProps>;
const Turbulence = lazy(
  () => import("./tabs/Turbulence"),
) as React.FC<TabProps>;
const Actuators = lazy(() => import("./tabs/Actuators")) as React.FC<TabProps>;
const ClosedLoop = lazy(
  () => import("./tabs/ClosedLoop"),
) as React.FC<TabProps>;
const Speed = lazy(() => import("./tabs/Speed")) as React.FC<TabProps>;
const Criteria = lazy(() => import("./tabs/Criteria")) as React.FC<TabProps>;

const tabPaths: Record<string, string> = {
  overview: "/",
  input: "/input",
  wavefront: "/wavefront",
  turbulence: "/turbulence",
  actuators: "/actuators",
  closedLoop: "/closed-loop",
  speed: "/speed",
  criteria: "/criteria",
};

const TAB_ORDER: TabKey[] = [
  "overview",
  "input",
  "wavefront",
  "turbulence",
  "actuators",
  "closedLoop",
  "speed",
  "criteria",
];

function tabForPath(pathname: string): TabKey {
  const entry = Object.entries(tabPaths).find(
    ([, p]) => p === pathname || pathname.startsWith(p + "/"),
  );
  return (entry ? entry[0] : "overview") as TabKey;
}

export default function App() {
  const [health, setHealth] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const location = useLocation();
  const navigate = useNavigate();
  const { setSource, setTab } = useSession();

  useEffect(() => {
    apiClient
      .health()
      .then((h) => {
        setHealth(h);
        // Reuse latest simulation if present, else create a default.
        if (!h.git_commit) return;
        // Runs are used to seed a default source id lazily in tabs.
      })
      .catch((err) => setError(err.message));
  }, []);

  const source = health?.data_source ?? null;

  // Sync session source with health provenance.
  useEffect(() => {
    if (health && source) setSource(null, source as any);
  }, [health, source, setSource]);

  const goToTab = (key: TabKey) => {
    setTab(key);
    navigate(tabPaths[key]);
  };

  // Keyboard shortcuts advertised in the nav: 1-8 jump, ←/→ step.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;

      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (
        target?.isContentEditable ||
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT"
      ) {
        return;
      }

      const current = TAB_ORDER.indexOf(tabForPath(location.pathname));
      let next: TabKey | null = null;

      if (/^[1-8]$/.test(event.key)) {
        next = TAB_ORDER[Number(event.key) - 1];
      } else if (event.key === "ArrowRight") {
        next = TAB_ORDER[(current + 1) % TAB_ORDER.length];
      } else if (event.key === "ArrowLeft") {
        next = TAB_ORDER[(current - 1 + TAB_ORDER.length) % TAB_ORDER.length];
      }

      if (!next) return;
      event.preventDefault();
      setTab(next);
      navigate(tabPaths[next]);
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [location.pathname, navigate, setTab]);

  if (error) {
    return (
      <div className="min-h-screen bg-slate-50 p-6 dark:bg-slate-900">
        <ErrorPanel title="Cannot reach backend API" message={error} />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <Header
        source={source}
        centroidBackend={health?.centroid_backend ?? null}
        modelsLoaded={health?.models_loaded ?? null}
        gitCommit={health?.git_commit ?? null}
        checkpointShas={health?.checkpoint_shas ?? null}
      />
      <Nav activeTab={tabForPath(location.pathname)} onTab={goToTab} />
      <main className="max-w-7xl mx-auto px-4 py-6">
        <Suspense
          fallback={
            <div className="h-64 flex items-center justify-center text-slate-400">
              loading tab…
            </div>
          }
        >
          <Routes>
            <Route path="/" element={<Overview health={health} />} />
            <Route path="/input" element={<InputSensor health={health} />} />
            <Route path="/wavefront" element={<Wavefront health={health} />} />
            <Route
              path="/turbulence"
              element={<Turbulence health={health} />}
            />
            <Route path="/actuators" element={<Actuators health={health} />} />
            <Route
              path="/closed-loop"
              element={<ClosedLoop health={health} />}
            />
            <Route path="/speed" element={<Speed health={health} />} />
            <Route path="/criteria" element={<Criteria health={health} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
      <Footer
        dataProvenance={health?.data_provenance ?? "—"}
        gitCommit={health?.git_commit ?? null}
        repoUrl="https://github.com/aditya-mensinkai/mini-project"
      />
    </div>
  );
}
