import type { IconName } from "../../components/primitives/Icon";

export type SoftwareCategory = "official" | "lab" | "developed";
export type SoftwareStatus = "official" | "usb-only" | "lab" | "development";
export type Platform =
  "Windows" | "macOS" | "Linux" | "iOS" | "Android" | "Web";
export type ResourceNetwork = "vpn" | "lab";
export type ResourceLink = {
  id: string;
  label: string;
  labelEn: string;
  url: string | null;
  audience: "public" | "lab";
  verification: "verified" | "provided" | "pending";
  sourceUrl: string | null;
  networkUrls?: { vpn: string | null; lab: string | null };
};
export type ResourceVersion = {
  id: string;
  label: string;
  platforms: Platform[];
  status: "recommended" | "alternative";
  description: string;
  descriptionEn: string;
  downloadLinks: ResourceLink[];
};
export type AdditionalTool = {
  id: string;
  title: string;
  titleEn: string;
  description: string;
  descriptionEn: string;
  requiresVpn: boolean;
  downloadLinks: ResourceLink[];
  websiteLinks?: ResourceLink[];
};
export type SoftwareResource = {
  id: string;
  title: string;
  titleEn: string;
  description: string;
  descriptionEn: string;
  category: SoftwareCategory;
  icon: IconName;
  logo?: {
    src: string;
    alt: string;
    plate: "light" | "dark";
    sourceUrl: string | null;
  };
  platforms: Platform[];
  status: SoftwareStatus;
  versions: ResourceVersion[];
  downloadLinks: ResourceLink[];
  websiteLinks: ResourceLink[];
  videoLinks: ResourceLink[];
  pdfGuides: ResourceLink[];
  additionalTools: AdditionalTool[];
  requiresVpn: boolean;
  displayOrder: number;
  tags: string[];
  tagsEn: string[];
  noteLinks?: ResourceLink[];
  notes: string[];
  notesEn: string[];
};
