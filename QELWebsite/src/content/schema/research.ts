import type { ContentRecord, ImageReference } from "./content";
export type ResearchArea = {
  title: string;
  summary: string;
  interests: readonly string[];
  cover?: ImageReference;
};
export type ResearchHighlight = {
  title: string;
  summary: string;
  category?: string;
  year?: number;
  figure?: ImageReference;
};
export type ResearchAreaRecord = ContentRecord<ResearchArea>;
export type ResearchHighlightRecord = ContentRecord<ResearchHighlight>;
