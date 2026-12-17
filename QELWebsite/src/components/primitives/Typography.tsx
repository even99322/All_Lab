import type { HTMLAttributes, ReactNode } from "react";

type TypographyProps = HTMLAttributes<HTMLElement> & {
  as?: "p" | "span" | "div" | "h1" | "h2" | "h3" | "h4" | "label" | "code";
  variant?:
    | "display"
    | "h1"
    | "h2"
    | "h3"
    | "h4"
    | "body-large"
    | "body"
    | "body-small"
    | "caption"
    | "label"
    | "code";
  children: ReactNode;
};

export function Typography({
  as: Component = "p",
  variant = "body",
  className = "",
  children,
  ...props
}: TypographyProps) {
  return (
    <Component
      className={`ui-type ui-type--${variant} ${className}`.trim()}
      {...props}
    >
      {children}
    </Component>
  );
}
