import type { ReactNode, SVGProps } from "react";
export function Stage({
  label,
  children,
  ...props
}: { label: string; children: ReactNode } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 480 260"
      className="qe-stage"
      role="img"
      aria-label={label}
      {...props}
    >
      {children}
    </svg>
  );
}
