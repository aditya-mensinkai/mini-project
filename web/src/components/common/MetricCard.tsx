interface MetricCardProps {
  title: string;
  value: React.ReactNode;
  unit?: string;
  subtitle?: string;
  source?: string;
  measuredAt?: string;
  computed?: boolean;
}

export function MetricCard({
  title,
  value,
  unit,
  subtitle,
  source,
  measuredAt,
  computed = false,
}: MetricCardProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-800">
      <div className="flex items-baseline gap-1">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{title}</span>
        {computed && (
          <span className="text-xs font-medium text-blue-600 dark:text-blue-400 ml-1">computed</span>
        )}
        <span className="text-3xl font-semibold text-slate-900 dark:text-slate-100">{value}</span>
        {unit && <span className="text-xs text-slate-400 dark:text-slate-500">{unit}</span>}
      </div>
      {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{subtitle}</p>}
      {source && (
        <p className="text-[10px] text-slate-400 dark:text-slate-500 mt-2 italic">
          source: {source}
        </p>
      )}
      {measuredAt && (
        <p className="text-[10px] text-slate-400 dark:text-slate-500 mt-1 italic">
          measured {measuredAt}
        </p>
      )}
    </div>
  );
}
