import { Link } from 'react-router-dom';
import { DataSourceBadge } from '../common/DataSourceBadge';

interface HeaderProps {
  source: 'synthetic' | 'uploaded' | 'recorded' | null;
  centroidBackend: string | null;
  modelsLoaded: Record<string, boolean> | null;
  gitCommit: string | null;
  checkpointShas: Record<string, string> | null;
}

export function Header({
  source,
  centroidBackend,
  modelsLoaded,
  gitCommit,
  checkpointShas,
}: HeaderProps) {
  const shortCommit = gitCommit ? gitCommit.slice(0, 7) : null;
  const sha = checkpointShas ? Object.entries(checkpointShas).map(([name, v]) => `${name}:${v.slice(0, 8)}`).join(', ') : null;

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-slate-50/80 backdrop-blur dark:border-slate-700 dark:bg-slate-900/80">
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-2">
          <Link to="/" className="flex items-center gap-2 font-semibold text-slate-900 dark:text-slate-100">
            <span className="text-lg">🔭</span>
            <span>shwfs-ao-pipeline</span>
          </Link>
          <DataSourceBadge source={source as any} />
        </div>
        <div className="flex flex-col gap-1 text-[11px] text-slate-500 dark:text-slate-400 font-mono">
          <div>
            backend: {centroidBackend ?? '—'} &bull;
            {modelsLoaded ? Object.entries(modelsLoaded).map(([k, v]) => `${k}:${v ? '✓' : '✗'}`).join(' ') : '—'}
          </div>
          <div>{shortCommit ? `commit: ${shortCommit}` : 'commit: —'}{sha ? `  •  ${sha}` : ''}</div>
        </div>
      </div>
    </header>
  );
}
