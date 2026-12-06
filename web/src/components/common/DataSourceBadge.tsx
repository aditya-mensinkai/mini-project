import type { DataSource } from '../../api/schema';

interface DataSourceBadgeProps {
  source: DataSource | null | undefined;
}

const LABEL: Record<string, string> = {
  synthetic: 'SYNTHETIC',
  uploaded: 'UPLOADED',
  recorded: 'RECORDED',
  null: '—',
  undefined: '—',
};

const VARIANT: Record<string, string> = {
  synthetic: 'bg-blue-50 border-blue-200 text-blue-900',
  uploaded: 'bg-amber-50 border-amber-200 text-amber-900',
  recorded: 'bg-slate-50 border-slate-200 text-slate-900',
  null: 'bg-slate-100 border-slate-200 text-slate-500',
  undefined: 'bg-slate-100 border-slate-200 text-slate-500',
};

export function DataSourceBadge({ source }: DataSourceBadgeProps) {
  const key = source ?? 'null';
  return (
    <span className={`inline-flex items-center rounded-md border px-2.5 py-0.5 text-xs font-mono font-medium ${VARIANT[key] ?? VARIANT.null}`}>
      {LABEL[key] ?? '—'}
    </span>
  );
}
