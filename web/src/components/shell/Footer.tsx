interface FooterProps {
  dataProvenance: string;
  gitCommit: string | null;
  repoUrl: string;
}

export function Footer({ dataProvenance, gitCommit, repoUrl }: FooterProps) {
  const shortCommit = gitCommit ? gitCommit.slice(0, 7) : null;
  return (
    <footer className="border-t border-slate-200 bg-slate-50 px-4 py-4 dark:border-slate-700 dark:bg-slate-900">
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {dataProvenance}
        {shortCommit ? ` &bull; commit ${shortCommit}` : ''}
        &bull;
        <a href={repoUrl} className="underline underline-offset-2 hover:text-blue-600 dark:hover:text-blue-400" target="_blank" rel="noreferrer">
          source
        </a>
      </p>
    </footer>
  );
}
