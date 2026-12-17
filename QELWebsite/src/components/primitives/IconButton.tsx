import type { ButtonHTMLAttributes, ReactNode } from "react";

type IconButtonProps = Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "aria-label"
> & {
  "aria-label": string;
  children: ReactNode;
  size?: "small" | "medium" | "large";
};

export function IconButton({
  children,
  size = "medium",
  className = "",
  type = "button",
  ...props
}: IconButtonProps) {
  return (
    <button
      className={`ui-icon-button ui-icon-button--${size} ${className}`.trim()}
      type={type}
      {...props}
    >
      {children}
    </button>
  );
}
