import type { ContentState, LocaleText } from "./content";

export type ResourceCategory =
  "publication" | "tutorial" | "software" | "research" | "guide";
export type ResourceType = "document" | "link" | "video" | "dataset";

/** Public-facing records only. Never put internal files in this schema. */
export type PublicResource = Readonly<{
  id: string;
  title: LocaleText;
  description: LocaleText;
  subtitle?: LocaleText;
  category: ResourceCategory;
  type: ResourceType;
  destination?: string;
  fileName?: string;
  fileFormat?: string;
  version?: string;
  lastUpdated?: string;
  tags?: readonly LocaleText[];
  visibility: "public" | "internal";
  state: ContentState;
  visible: boolean;
}>;
