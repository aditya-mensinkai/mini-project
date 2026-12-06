import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type TabKey = 'overview' | 'input' | 'wavefront' | 'turbulence' | 'actuators' | 'closedLoop' | 'speed' | 'criteria';

interface SessionState {
  sourceId: string | null;
  dataSource: 'synthetic' | 'uploaded' | 'recorded' | null;
  frameIndex: number;
  method: string;
  presenter: boolean;
  activeTab: TabKey;
  setSource: (id: string | null, source: 'synthetic' | 'uploaded' | 'recorded' | null) => void;
  setFrame: (i: number) => void;
  setMethod: (m: string) => void;
  setPresenter: (p: boolean) => void;
  setTab: (t: TabKey) => void;
}

export const useSession = create<SessionState>()(
  persist(
    (set) => ({
      sourceId: null,
      dataSource: null,
      frameIndex: 0,
      method: 'svd',
      presenter: false,
      activeTab: 'overview',
      setSource: (id, source) => set({ sourceId: id, dataSource: source }),
      setFrame: (i) => set({ frameIndex: i }),
      setMethod: (m) => set({ method: m }),
      setPresenter: (p) => set({ presenter: p }),
      setTab: (t) => set({ activeTab: t }),
    }),
    { name: 'shwfs-session' },
  ),
);
