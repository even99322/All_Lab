import type { MemberLinkPlatform } from "../../content/schema/people";

export function memberLinkPlatform(
  href: string,
  explicit?: MemberLinkPlatform,
): MemberLinkPlatform {
  if (explicit) return explicit;
  const host = new URL(href).hostname.toLowerCase().replace(/^www\./, "");
  if (host === "github.com" || host === "gist.github.com") return "github";
  if (host === "linkedin.com") return "linkedin";
  if (host.startsWith("scholar.google.")) return "google-scholar";
  if (host === "orcid.org") return "orcid";
  return "website";
}
