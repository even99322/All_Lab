import { useId, type InputHTMLAttributes, type ReactNode } from "react";

type RadioProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
  children?: ReactNode;
};

export function Radio({ children, id, className = "", ...props }: RadioProps) {
  const generatedId = useId();
  return (
    <label className={`ui-check ${className}`.trim()}>
      <input id={id ?? generatedId} type="radio" {...props} />
      {children && <span>{children}</span>}
    </label>
  );
}
