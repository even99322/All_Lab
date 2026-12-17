import type { ContentRecord, ImageReference, LocaleText } from "./content";
export type PublicationType =
  "journal" | "conference" | "preprint" | "thesis" | "other";
export type Publication = {
  title: LocaleText;
  authors: readonly string[];
  venue?: string;
  year?: number;
  doi?: string;
  url?: string;
  abstract?: LocaleText;
  categories?: readonly string[];
  type: PublicationType;
  figure?: ImageReference;
  featured?: boolean;
};
export type PublicationRecord = ContentRecord<Publication>;
