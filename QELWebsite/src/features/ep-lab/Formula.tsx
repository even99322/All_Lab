import katex from "katex";
import "katex/dist/katex.min.css";
import { useMemo } from "react";

/** Renders one TeX expression with KaTeX. Errors render as visible red text. */
export function Formula({
  tex,
  display = false,
  label,
}: {
  tex: string;
  display?: boolean;
  label?: string;
}) {
  const html = useMemo(
    () =>
      katex.renderToString(tex, {
        displayMode: display,
        throwOnError: false,
        strict: "ignore",
        output: "htmlAndMathml",
      }),
    [tex, display],
  );
  const Tag = display ? "div" : "span";
  return (
    <Tag
      className={display ? "ep-formula ep-formula-display" : "ep-formula"}
      aria-label={label}
      // KaTeX output from fixed, source-controlled TeX strings only.
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
