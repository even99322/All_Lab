import type { HTMLAttributes, ReactNode } from "react";

type ContainerProps = HTMLAttributes<HTMLElement> & {
  children: ReactNode;
  as?: "div" | "section" | "main";
  size?: "narrow" | "default" | "wide" | "full";
};

export function Container({
  as: Component = "div",
  size = "default",
  className = "",
  children,
  ...props
}: ContainerProps) {
  return (
    <Component
      className={`ui-container ui-container--${size} ${className}`.trim()}
      {...props}
    >
      {children}
    </Component>
  );
}
