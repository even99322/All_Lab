import type { SVGProps } from "react";

const paths = {
  maximize: "M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5",
  reset: "M3 11a9 9 0 1 1 2 7M3 4v7h7",
  rotate: "M20 7a9 9 0 0 0-15-2L3 7m0-4v4h4M4 17a9 9 0 0 0 15 2l2-2m0 4v-4h-4",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7Zm13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  pause: "M8 5v14M16 5v14",
  play: "m7 4 14 8-14 8V4Z",
  home: "M3 10 12 3l9 7M5 9v12h5v-7h4v7h5V9",
  research: "M9 3h6M10 3v7L4 20h16l-6-10V3M8 15h8",
  school:
    "m2 9 10-5 10 5-10 5-10-5Zm4 2v5c3.6 2.7 8.4 2.7 12 0v-5m-12 3 6 3 6-3",
  book: "M12 5v16M12 5C8 2 4 3 2 4v15c3-1 6-1 10 2 4-3 7-3 10-2V4c-2-1-6-2-10 1Z",
  people:
    "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M16 4a4 4 0 0 1 0 8M22 21v-2a4 4 0 0 0-3-3M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  folder: "M3 7V4h6l2 3h10v13H3V7Z",
  grid: "M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z",
  code: "m8 6-6 6 6 6m8-12 6 6-6 6m-3-15-2 18",
  video: "M3 5h13v14H3Zm13 5 6-4v12l-6-4",
  equipment: "M7 3h10v18H7ZM10 7h4M10 11h4M10 17h4",
  monitor: "M3 3h18v13H3ZM8 21h8M12 16v5",
  bell: "M18 8a6 6 0 0 0-12 0c0 7-3 8-3 8h18s-3-1-3-8M10 21h4",
  settings: "M4 7h16M4 17h16M8 4v6M16 14v6",
  mail: "M3 5h18v14H3Zm0 0 9 8 9-8",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  menu: "M4 6h16M4 12h16M4 18h16",
  close: "m6 6 12 12M6 18 18 6",
  search: "M16 10a6 6 0 1 1-12 0 6 6 0 0 1 12 0Zm-1 5 6 6",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  shield: "m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Zm0 4v6m0 3v1",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2",
  spark: "m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z",
  copy: "M9 9h12v12H9ZM15 5V3H3v12h2",
  check: "m5 12 4 4L19 6",
  image: "M4 4h16v16H4zM4 15l5-5 4 4 3-3 4 4",
  link: "M10 13a5 5 0 0 0 7.1 0l3-3a5 5 0 0 0-7.1-7.1l-1.7 1.7m2.7 6.4a5 5 0 0 0-7.1 0l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.7",
} as const;

export type IconName = keyof typeof paths;
/** Decorative companion: the adjacent text or parent control supplies its name. */
export function Icon({
  name,
  className = "",
  ...props
}: { name: IconName } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      {...props}
      aria-hidden="true"
      focusable="false"
      className={`qel-icon ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
