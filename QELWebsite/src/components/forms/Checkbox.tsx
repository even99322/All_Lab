import { useId, type InputHTMLAttributes, type ReactNode } from "react";

type CheckboxProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
  children?: ReactNode;
};

export function Checkbox({
  children,
  id,
  className = "",
  ...props
}: CheckboxProps) {
  const generatedId = useId();
  return (
    <label className={`ui-check ${className}`.trim()}>
      <input id={id ?? generatedId} type="checkbox" {...props} />
      {children && <span>{children}</span>}
    </label>
  );
}
