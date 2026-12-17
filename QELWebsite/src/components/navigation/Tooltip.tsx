import { cloneElement, isValidElement, useId, type ReactNode } from "react";

type TooltipProps = { content: string; children: ReactNode };

export function Tooltip({ content, children }: TooltipProps) {
  const tooltipId = useId();
  const child = isValidElement<{ "aria-describedby"?: string }>(children)
    ? cloneElement(children, {
        "aria-describedby": [children.props["aria-describedby"], tooltipId]
          .filter(Boolean)
          .join(" "),
      })
    : children;
  return (
    <span className="ui-tooltip">
      {child}
      <span className="ui-tooltip__content" id={tooltipId} role="tooltip">
        {content}
      </span>
    </span>
  );
}
