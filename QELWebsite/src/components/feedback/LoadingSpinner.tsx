type LoadingSpinnerProps = {
  label?: string;
  size?: "small" | "medium" | "large";
};

export function LoadingSpinner({
  label = "Loading",
  size = "medium",
}: LoadingSpinnerProps) {
  return (
    <span
      aria-label={label}
      className={`ui-spinner ui-spinner--${size}`}
      role="status"
    >
      <span aria-hidden="true" />
    </span>
  );
}
