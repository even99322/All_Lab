import { IconButton } from "../primitives/IconButton";

type ToastProps = {
  title: string;
  description?: string;
  variant?: "info" | "success" | "warning" | "error";
  onDismiss?: () => void;
};

export function Toast({
  title,
  description,
  variant = "info",
  onDismiss,
}: ToastProps) {
  return (
    <div
      aria-label={title}
      className={`ui-toast ui-toast--${variant}`}
      role={variant === "error" ? "alert" : "status"}
    >
      <span aria-hidden="true" className="ui-toast__mark">
        {variant === "success" ? "✓" : "i"}
      </span>
      <div>
        <strong>{title}</strong>
        {description && <p>{description}</p>}
      </div>
      {onDismiss && (
        <IconButton
          aria-label="Dismiss notification"
          onClick={onDismiss}
          size="small"
        >
          ×
        </IconButton>
      )}
    </div>
  );
}
