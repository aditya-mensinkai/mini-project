interface ClaimStripProps {
  claim: string;
  evidence: React.ReactNode;
  endpoint: string;
  codeFile: string;
}

export function ClaimStrip({ claim, evidence, endpoint, codeFile }: ClaimStripProps) {
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/30 dark:bg-amber-900/20">
      <div className="flex items-start gap-2">
        <span className="flex-shrink-0 text-amber-600 dark:text-amber-400">▸</span>
        <div className="flex-1">
          <p className="text-sm text-amber-900 dark:text-amber-100">{claim}</p>
          <p className="text-xs text-amber-700 dark:text-amber-300 mt-1">
            <span className="font-semibold">evidence:</span> {evidence}
          </p>
          <p className="text-[10px] text-amber-500 dark:text-amber-400 mt-1 italic">
            endpoint: {endpoint} &bull; code: {codeFile}
          </p>
        </div>
      </div>
    </div>
  );
}
