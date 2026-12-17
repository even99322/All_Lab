import {
  cloneElement,
  isValidElement,
  type ReactElement,
  type ReactNode,
} from "react";

type FormFieldProps = {
  id: string;
  label: string;
  children: ReactNode;
  hint?: string;
  error?: string;
  required?: boolean;
};

export function FormField({
  id,
  label,
  children,
  hint,
  error,
  required = false,
}: FormFieldProps) {
  const describedBy =
    [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") ||
    undefined;
  const childProps = isValidElement(children)
    ? (children.props as {
        "aria-describedby"?: string;
        "aria-invalid"?: boolean;
      })
    : undefined;
  const control = isValidElement(children)
    ? cloneElement(
        children as ReactElement<{
          id?: string;
          "aria-describedby"?: string;
          "aria-invalid"?: boolean;
        }>,
        {
          id,
          "aria-describedby":
            [childProps?.["aria-describedby"], describedBy]
              .filter(Boolean)
              .join(" ") || undefined,
          "aria-invalid": error ? true : childProps?.["aria-invalid"],
        },
      )
    : children;
  return (
    <div className="ui-form-field">
      <label className="ui-form-field__label" htmlFor={id}>
        {label}
        {required && (
          <span aria-hidden="true" className="ui-form-field__required">
            {" "}
            *
          </span>
        )}
      </label>
      <div>{control}</div>
      {hint && (
        <p className="ui-form-field__hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {error && (
        <p className="ui-form-field__error" id={`${id}-error`} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
