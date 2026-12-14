"use client";

import katex from "katex";

interface MathTextProps {
  latex: string;
  displayMode?: boolean;
  className?: string;
}

export function MathText({ latex, displayMode = false, className = "" }: MathTextProps) {
  let html = "";
  try {
    html = katex.renderToString(latex, {
      throwOnError: false,
      displayMode,
      strict: false,
    });
  } catch {
    return <code className={className}>{latex}</code>;
  }

  return (
    <span
      className={className}
      dangerouslySetInnerHTML={{ __html: html }}
      aria-label={`Equation: ${latex}`}
    />
  );
}
