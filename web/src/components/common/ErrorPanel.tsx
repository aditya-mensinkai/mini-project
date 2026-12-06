interface ErrorPanelProps {
  title: string;
  code?: string | number;
  message: string;
  detail?: string;
  onRetry?: () => void;
  retryLabel?: string;
}

export function ErrorPanel({
  title,
  code,
  message,
  detail,
  onRetry,
  retryLabel = 'Retry',
}: ErrorPanelProps) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-red-900">{title}</h3>
          {code !== undefined && (
            <p className="text-xs font-mono text-red-700">code: {String(code)}</p>
          )}
          <p className="text-sm text-red-800">{message}</p>
          {detail && <p className="text-xs text-red-600 mt-1">{detail}</p>}
        </div>
        {onRetry && (
          <button
            onClick={onRetry}
            className="inline-flex items-center rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50"
          >
            {retryLabel}
          </button>
        )}
      </div>
    </div>
  );
}
