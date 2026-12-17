import type { HTMLAttributes } from "react";

type SkeletonProps = HTMLAttributes<HTMLSpanElement> & {
  width?: string;
  height?: string;
  rounded?: boolean;
};

export function Skeleton({
  width = "100%",
  height = "1rem",
  rounded = false,
  className = "",
  style,
  ...props
}: SkeletonProps) {
  return (
    <span
      aria-hidden="true"
      className={`ui-skeleton${rounded ? " ui-skeleton--rounded" : ""} ${className}`.trim()}
      style={{ width, height, ...style }}
      {...props}
    />
  );
}
