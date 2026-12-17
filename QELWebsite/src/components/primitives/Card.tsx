import type { HTMLAttributes, ReactNode } from "react";

type CardProps = HTMLAttributes<HTMLElement> & {
  children: ReactNode;
  as?: "article" | "section" | "div";
  padding?: "compact" | "comfortable" | "spacious";
};

export function Card({
  as: Component = "article",
  padding = "comfortable",
  className = "",
  children,
  ...props
}: CardProps) {
  return (
    <Component
      className={`ui-card ui-card--${padding} ${className}`.trim()}
      {...props}
    >
      {children}
    </Component>
  );
}
