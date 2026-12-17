export type ContentState = "pending" | "draft" | "verified" | "published";
export type LocaleText = Readonly<{ "zh-TW": string; en: string }>;
export type Localized<T> = Readonly<Record<"zh-TW" | "en", T>>;
export type ContentRecord<T extends object> = Readonly<{
  id: string;
  state: ContentState;
  displayOrder: number;
  visible: boolean;
  content: Localized<T>;
}>;
export type ImageReference = Readonly<{
  src: string;
  /** Original supplied still image used when the visitor prefers reduced motion. */
  stillSrc?: string;
  alt: LocaleText;
  credit?: LocaleText;
  fit?: "cover" | "contain";
}>;
export type MediaSlotId =
  | "instrument-photo"
  | "code-generator-portrait"
  | "home-hero"
  | "laboratory-overview"
  | "research-area"
  | "research-highlight"
  | "professor-portrait"
  | "member-portrait"
  | "publication-figure"
  | "news-thumbnail";
export type MediaSlotSpec = Readonly<{
  id: MediaSlotId;
  ratio: "wide" | "landscape" | "portrait" | "square";
  fit?: "cover" | "contain";
  image?: ImageReference;
  caption?: LocaleText;
}>;
