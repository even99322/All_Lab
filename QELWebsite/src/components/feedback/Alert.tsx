import type { HTMLAttributes, ReactNode } from "react";

type AlertProps = HTMLAttributes<HTMLDivElement> & {
  title?: string;
  variant?: "info" | "success" | "warning" | "error";
  children: ReactNode;
};

export function Alert({
  title,
  variant = "info",
  children,
  className = "",
  ...props
}: AlertProps) {
  return (
    <div
      aria-label={title}
      className={`ui-alert ui-alert--${variant} ${className}`.trim()}
      role={variant === "error" ? "alert" : "status"}
      {...props}
    >
      <span aria-hidden="true" className="ui-alert__mark">
        {variant === "success"
          ? "✓"
          : variant === "warning"
            ? "!"
            : variant === "error"
              ? "×"
              : "i"}
      </span>
      <div>
        {title && <h3>{title}</h3>}
        <div>{children}</div>
      </div>
    </div>
  );
}
