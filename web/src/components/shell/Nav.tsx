import { type TabKey } from '../../state/session';

interface NavProps {
  activeTab: TabKey;
  onTab: (key: TabKey) => void;
}

const TABS: Array<{ key: TabKey; label: string; path: string; shortcut: string }> = [
  { key: 'overview', label: 'Overview', path: '/', shortcut: '1' },
  { key: 'input', label: 'Input & Sensor', path: '/input', shortcut: '2' },
  { key: 'wavefront', label: 'Wavefront', path: '/wavefront', shortcut: '3' },
  { key: 'turbulence', label: 'Turbulence', path: '/turbulence', shortcut: '4' },
  { key: 'actuators', label: 'Actuators', path: '/actuators', shortcut: '5' },
  { key: 'closedLoop', label: 'Closed Loop (playback)', path: '/closed-loop', shortcut: '6' },
  { key: 'speed', label: 'Speed', path: '/speed', shortcut: '7' },
  { key: 'criteria', label: 'Criteria', path: '/criteria', shortcut: '8' },
];

export function Nav({ activeTab, onTab }: NavProps) {
  return (
    <nav className="border-b border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-900">
      <div className="flex px-4">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => onTab(t.key)}
            className={`flex items-center gap-1.5 px-4 py-3 text-sm font-medium transition ${
              activeTab === t.key
                ? 'border-b-2 border-blue-600 bg-blue-50 text-blue-700 dark:bg-blue-900/20 dark:text-blue-300'
                : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
            }`}
          >
            <span className="text-[10px] text-slate-400 font-mono">{t.shortcut}</span>
            {t.label}
          </button>
        ))}
      </div>
      <div className="flex justify-end px-4 py-2 text-[11px] text-slate-400 dark:text-slate-500">
        keys 1-8 jump &bull; &larr;/&rarr; step
      </div>
    </nav>
  );
}
