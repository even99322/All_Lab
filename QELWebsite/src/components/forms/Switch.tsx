import { useId, type InputHTMLAttributes, type ReactNode } from "react";

type SwitchProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
  children?: ReactNode;
};

export function Switch({
  children,
  id,
  className = "",
  ...props
}: SwitchProps) {
  const generatedId = useId();
  return (
    <label className={`ui-switch ${className}`.trim()}>
      <input id={id ?? generatedId} role="switch" type="checkbox" {...props} />
      <span aria-hidden="true" className="ui-switch__track">
        <span />
      </span>
      {children && <span className="ui-switch__label">{children}</span>}
    </label>
  );
}
