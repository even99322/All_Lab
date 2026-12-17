import type { ContentState, ImageReference, LocaleText } from "./content";

export type NewsCategory =
  "announcement" | "event" | "publication" | "award" | "other";

export type NewsBodyBlock =
  | Readonly<{ type: "paragraph"; text: LocaleText }>
  | Readonly<{ type: "heading"; text: LocaleText }>
  | Readonly<{ type: "quote"; text: LocaleText; attribution?: LocaleText }>
  | Readonly<{ type: "list"; items: readonly LocaleText[] }>;

export type NewsArticle = Readonly<{
  id: string;
  slug: string;
  title: LocaleText;
  summary: LocaleText;
  body: Readonly<Record<"zh-TW" | "en", readonly NewsBodyBlock[]>>;
  category: NewsCategory;
  publishedAt: string;
  author?: LocaleText;
  cover?: ImageReference;
  gallery?: readonly ImageReference[];
  relatedArticleIds?: readonly string[];
  tags?: readonly LocaleText[];
  state: ContentState;
  visible: boolean;
  featured: boolean;
  seo?: Readonly<{ title?: LocaleText; description?: LocaleText }>;
}>;
