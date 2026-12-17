import type { MemberLinkPlatform } from "../../content/schema/people";
import { Icon } from "../primitives/Icon";
import { memberLinkPaths } from "./member-link-paths";

export function MemberLinkIcon({ platform }: { platform: MemberLinkPlatform }) {
  if (platform === "game")
    return (
      <svg
        aria-hidden="true"
        focusable="false"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M7.3 7h9.4c2.1 0 3.3 1.7 3.7 3.8l1 5.3c.6 3.2-1.3 4.2-3.1 2.5l-2.7-2.4H8.4l-2.7 2.4c-1.8 1.7-3.7.7-3.1-2.5l1-5.3C4 8.7 5.2 7 7.3 7Z" />
        <path d="M7 10v4m-2-2h4" />
        <circle cx="16" cy="11" r=".65" fill="currentColor" stroke="none" />
        <circle cx="18" cy="13" r=".65" fill="currentColor" stroke="none" />
      </svg>
    );
  const key = platform === "google-scholar" ? "googlescholar" : platform;
  if (key === "custom") return <Icon name="link" />;
  if (key === "website")
    return (
      <svg
        aria-hidden="true"
        focusable="false"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
      >
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c-5 5-5 13 0 18 5-5 5-13 0-18Z" />
      </svg>
    );
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 24 24"
      fill="currentColor"
    >
      <path d={memberLinkPaths[key]} />
    </svg>
  );
}
