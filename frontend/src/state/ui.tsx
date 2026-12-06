import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

interface UIState {
  dark: boolean;
  presentation: boolean;
  demo: boolean;
  toggleDark: () => void;
  togglePresentation: () => void;
  setDemo: (v: boolean) => void;
}

const Ctx = createContext<UIState | null>(null);

export function UIProvider({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(() => localStorage.getItem("ao-theme") !== "light");
  const [presentation, setPresentation] = useState(false);
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("ao-theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key.toLowerCase() === "f") setPresentation((p) => !p);
      if (e.key.toLowerCase() === "t") setDark((d) => !d);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <Ctx.Provider value={{
      dark, presentation, demo,
      toggleDark: () => setDark((d) => !d),
      togglePresentation: () => setPresentation((p) => !p),
      setDemo,
    }}>
      {children}
    </Ctx.Provider>
  );
}

export function useUI(): UIState {
  const c = useContext(Ctx);
  if (!c) throw new Error("useUI outside UIProvider");
  return c;
}