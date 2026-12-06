import { useState } from 'react';

interface ApiCallDrawerProps {
  open: boolean;
  onClose: () => void;
  endpoint: string;
  method: string;
  requestJson?: string;
  responseJson?: string;
  responseTimeMs?: number;
  responseSizeBytes?: number;
}

export function ApiCallDrawer({
  open,
  onClose,
  endpoint,
  method,
  requestJson,
  responseJson,
  responseTimeMs,
  responseSizeBytes,
}: ApiCallDrawerProps) {
  const [copied, setCopied] = useState(false);

  const copyCurl = () => {
    const parts = [`curl -X ${method} "${endpoint}" -H "Content-Type: application/json"`];
    if (requestJson) parts.push(`-d '${requestJson}'`);
    navigator.clipboard.writeText(parts.join(' \\\n  '));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="fixed inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-2xl max-h-[90vh] rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-700 dark:bg-slate-800 overflow-y-auto">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">API Call</h3>
          <button onClick={onClose} className="rounded-md p-2 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300">
            <span className="sr-only">Close</span>
            &times;
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">Endpoint</p>
            <div className="text-xs font-mono text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-700 rounded p-2 break-all">
              {method} {endpoint}
            </div>
          </div>
          <div className="md:col-span-2">
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">Request</p>
            <div className="text-xs font-mono text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-700 rounded p-2 break-all">
              {requestJson ?? '—'}
            </div>
          </div>
          <div className="md:col-span-2">
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">Response</p>
            <div className="text-xs font-mono text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-700 rounded p-2 break-all">
              {responseJson ?? '—'}
            </div>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-4 text-xs text-slate-500 dark:text-slate-400">
          {responseTimeMs !== undefined && <span>response time: {responseTimeMs} ms</span>}
          {responseSizeBytes !== undefined && <span>response size: {responseSizeBytes} bytes</span>}
          {requestJson && (
            <button onClick={copyCurl} className="flex items-center gap-1 underline underline-offset-2 hover:text-blue-600 dark:hover:text-blue-400">
              {copied ? 'copied!' : 'copy as curl'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
