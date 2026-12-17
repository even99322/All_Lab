import type { HTMLAttributes } from "react";

type DividerProps = HTMLAttributes<HTMLHRElement> & {
  orientation?: "horizontal" | "vertical";
};

export function Divider({
  orientation = "horizontal",
  className = "",
  ...props
}: DividerProps) {
  return (
    <hr
      aria-orientation={orientation}
      className={`ui-divider ui-divider--${orientation} ${className}`.trim()}
      role="separator"
      {...props}
    />
  );
}
