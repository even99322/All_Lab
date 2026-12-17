import type { HTMLAttributes, ReactNode } from "react";
import type { SpacingStep } from "./Stack";

type GridProps = HTMLAttributes<HTMLDivElement> & {
  children: ReactNode;
  columns?: 1 | 2 | 3 | 4 | 5 | 6;
  gap?: SpacingStep;
  minColumnWidth?: "small" | "medium" | "large";
};

export function Grid({
  children,
  columns = 2,
  gap = 4,
  minColumnWidth,
  className = "",
  ...props
}: GridProps) {
  return (
    <div
      className={`ui-grid ui-grid--${columns} ui-grid--gap-${gap}${minColumnWidth ? ` ui-grid--auto-${minColumnWidth}` : ""} ${className}`.trim()}
      {...props}
    >
      {children}
    </div>
  );
}
