import type { HTMLAttributes, ReactNode } from "react";

export type SpacingStep = 1 | 2 | 3 | 4 | 5 | 6 | 8 | 10 | 12 | 16;
type StackProps = HTMLAttributes<HTMLDivElement> & {
  children: ReactNode;
  direction?: "row" | "column";
  gap?: SpacingStep;
  align?: "start" | "center" | "end" | "stretch";
  justify?: "start" | "center" | "between" | "end";
  wrap?: boolean;
};

export function Stack({
  children,
  direction = "column",
  gap = 4,
  align = "stretch",
  justify = "start",
  wrap = false,
  className = "",
  ...props
}: StackProps) {
  return (
    <div
      className={`ui-stack ui-stack--${direction} ui-stack--gap-${gap} ui-stack--align-${align} ui-stack--justify-${justify}${wrap ? " ui-stack--wrap" : ""} ${className}`.trim()}
      {...props}
    >
      {children}
    </div>
  );
}
