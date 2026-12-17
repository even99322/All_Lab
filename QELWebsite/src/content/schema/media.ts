import type { MediaSlotSpec } from "./content";
export const mediaSlotDefaults: Readonly<
  Record<MediaSlotSpec["id"], MediaSlotSpec>
> = {
  "instrument-photo": {
    id: "instrument-photo",
    ratio: "landscape",
    fit: "contain",
  },
  "code-generator-portrait": {
    id: "code-generator-portrait",
    ratio: "portrait",
  },
  "home-hero": { id: "home-hero", ratio: "wide" },
  "laboratory-overview": { id: "laboratory-overview", ratio: "wide" },
  "research-area": { id: "research-area", ratio: "landscape" },
  "research-highlight": { id: "research-highlight", ratio: "wide" },
  "professor-portrait": { id: "professor-portrait", ratio: "portrait" },
  "member-portrait": { id: "member-portrait", ratio: "square" },
  "publication-figure": {
    id: "publication-figure",
    ratio: "landscape",
    fit: "contain",
  },
  "news-thumbnail": { id: "news-thumbnail", ratio: "wide" },
};
