import type { ContentRecord, MediaSlotSpec } from "../schema/content";
import { researchAreas } from "./research";

export type HomeSectionContent = {
  title: string;
  summary: string;
  media: MediaSlotSpec;
};

export const homepageMedia = {
  hero: { id: "home-hero", ratio: "wide" },
  laboratory: { id: "laboratory-overview", ratio: "wide" },
  highlight: { id: "research-highlight", ratio: "wide" },
  news: { id: "news-thumbnail", ratio: "wide" },
} satisfies Record<string, MediaSlotSpec>;

/** The homepage derives its proposed research previews from the shared records. */
export const proposedResearchAreas: readonly ContentRecord<HomeSectionContent>[] =
  researchAreas.map((area) => ({
    ...area,
    content: {
      "zh-TW": {
        title: area.content["zh-TW"].title,
        summary: area.content["zh-TW"].summary,
        media: { id: "research-area", ratio: "landscape" },
      },
      en: {
        title: area.content.en.title,
        summary: area.content.en.summary,
        media: { id: "research-area", ratio: "landscape" },
      },
    },
  }));

export const homepageContentState: ContentRecord<{ note: string }> = {
  id: "homepage-public-content",
  state: "pending",
  displayOrder: 0,
  visible: true,
  content: {
    "zh-TW": { note: "網站版型預覽 · 真實實驗室資訊將於核實後加入" },
    en: {
      note: "Website preview · verified laboratory information will be added later",
    },
  },
};
