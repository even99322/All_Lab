import type {
  ResourceLink,
  ResourceNetwork,
  SoftwareCategory,
  SoftwareResource,
} from "./types";
import { siteContent } from "../../content/siteContent";

/** The VPN https entrance lives in the NAS website folder (not in the public repository). */
const PLATFORM_HTTPS =
  siteContent().links.platformHttps ?? "http://100.114.33.20:8765/portal";

export const softwareCategories: SoftwareCategory[] = [
  "official",
  "lab",
  "developed",
];
export function findSoftwareResources(
  records: readonly SoftwareResource[],
  query: string,
  category: SoftwareCategory,
): SoftwareResource[] {
  const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return records
    .filter((r) => {
      if (!terms.length) return r.category === category;
      const text = [
        r.title,
        r.titleEn,
        r.description,
        r.descriptionEn,
        ...r.tags,
        ...r.tagsEn,
        ...r.notes,
        ...r.notesEn,
        ...(r.noteLinks ?? []).flatMap((link) => [link.label, link.labelEn]),
        r.status,
        ...r.platforms,
        ...r.versions.flatMap((v) => [
          v.id,
          v.label,
          v.description,
          v.descriptionEn,
          v.status,
          ...v.platforms,
        ]),
        ...r.additionalTools.flatMap((a) => [
          a.title,
          a.titleEn,
          a.description,
          a.descriptionEn,
        ]),
      ]
        .join(" ")
        .toLocaleLowerCase();
      return terms.every((term) => text.includes(term));
    })
    .sort((a, b) => a.displayOrder - b.displayOrder);
}
// External anchors do not verify a VPN connection or authorize a lab service.
// Only the explicitly supplied lab entrances are enabled; never fetch/proxy them.
const labEntrances = new Set([
  PLATFORM_HTTPS,
  "http://100.114.33.20:8080/",
  "http://100.114.33.20:8765/get",
  "http://192.168.50.2:8080/",
  "http://192.168.50.2:8765/get",
  "http://100.114.33.20:8765/",
  "http://192.168.50.2:8765/",
  "http://100.114.33.20:8765/m",
  "http://192.168.50.2:8765/m",
]);
const suppliedGuides = new Set([
  "/software-guides/lab-vpn-guide.pdf",
  "/software-guides/paper-library-guide.pdf",
  "/software-guides/measurement-guide.pdf",
  "/software-guides/log-viewer-guide.pdf",
]);
export function publicResourceUrl(
  link: ResourceLink,
  status: SoftwareResource["status"],
  network: ResourceNetwork = "vpn",
): string | null {
  const selectedUrl =
    link.audience === "lab" && link.networkUrls
      ? link.networkUrls[network]
      : link.url;
  if (
    status === "development" ||
    link.verification === "pending" ||
    !selectedUrl
  )
    return null;
  if (link.audience === "lab") {
    const url = selectedUrl;
    return link.verification === "provided" && url && labEntrances.has(url)
      ? url
      : null;
  }
  if (suppliedGuides.has(selectedUrl))
    return link.verification === "provided" ? selectedUrl : null;
  if (link.verification !== "verified") return null;
  try {
    const url = new URL(selectedUrl);
    if (
      url.protocol !== "https:" ||
      url.username ||
      url.password ||
      /(^|\.)example\.(com|org|net)$/.test(url.hostname) ||
      !url.hostname.includes(".")
    )
      return null;
    const host = url.hostname;
    if (
      /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|100\.)/.test(
        host,
      ) ||
      host.endsWith(".local") ||
      host.endsWith(".ts.net")
    )
      return null;
    return selectedUrl;
  } catch {
    return null;
  }
}
