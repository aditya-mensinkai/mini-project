import katex from "katex";
import "katex/dist/katex.min.css";

// Render a LaTeX string with KaTeX. `block` = display mode.
export function Math({ tex, block = false }: { tex: string; block?: boolean }) {
  const html = katex.renderToString(tex, { displayMode: block, throwOnError: false });
  return <span className={block ? "block my-3 overflow-x-auto" : "inline"} dangerouslySetInnerHTML={{ __html: html }} />;
}