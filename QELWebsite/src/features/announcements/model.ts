import type { LocaleText } from "../../content/schema/content";
import type { NewsArticle, NewsCategory } from "../../content/schema/news";
export const categories = [
  "announcement",
  "event",
  "publication",
  "award",
  "other",
] as const;
export type Audience = "internal" | "public";
export type Announcement = {
  id: string;
  title: LocaleText;
  summary: LocaleText;
  body: LocaleText;
  author: string;
  date: string;
  category: NewsCategory;
  audience: Audience;
  status: "draft" | "published";
  updatedAt: string;
};
export type Snapshot = {
  schemaVersion: 1;
  revision: number;
  items: Announcement[];
};
export type Issue =
  "validation" | "storage" | "conflict" | "corrupt" | "version" | "limit";
export class AnnouncementError extends Error {
  constructor(public code: Issue) {
    super(code);
  }
}
export const emptySnapshot = (): Snapshot => ({
  schemaVersion: 1,
  revision: 0,
  items: [],
});
export function newAnnouncement(): Announcement {
  const now = new Date();
  const date = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
  ].join("-");
  return {
    id: crypto.randomUUID(),
    title: { en: "", "zh-TW": "" },
    summary: { en: "", "zh-TW": "" },
    body: { en: "", "zh-TW": "" },
    author: "",
    date,
    category: "announcement",
    audience: "internal",
    status: "draft",
    updatedAt: now.toISOString(),
  };
}
const text = (s: unknown, max: number): s is string =>
  typeof s === "string" &&
  s.length <= max &&
  !Array.from(s).some((c) => {
    const n = c.charCodeAt(0);
    return n === 127 || (n < 32 && ![9, 10, 13].includes(n));
  });
export function validDate(s: string) {
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(s) ||
    +s.slice(0, 4) < 1900 ||
    +s.slice(0, 4) > 2100
  )
    return false;
  const date = new Date(s + "T00:00:00Z");
  return Number.isFinite(+date) && date.toISOString().slice(0, 10) === s;
}
export function validateAnnouncement(value: unknown): Announcement {
  if (!value || typeof value !== "object")
    throw new AnnouncementError("validation");
  const d = value as Announcement;
  if (
    !text(d.id, 80) ||
    !/^[a-z0-9][a-z0-9-]*$/.test(d.id) ||
    !text(d.author, 100) ||
    typeof d.date !== "string" ||
    !validDate(d.date) ||
    !categories.includes(d.category) ||
    !["public", "internal"].includes(d.audience) ||
    !["draft", "published"].includes(d.status) ||
    typeof d.updatedAt !== "string" ||
    !Number.isFinite(Date.parse(d.updatedAt))
  )
    throw new AnnouncementError("validation");
  for (const [key, max] of [
    ["title", 160],
    ["summary", 320],
    ["body", 20000],
  ] as const) {
    if (!d[key] || !text(d[key].en, max) || !text(d[key]["zh-TW"], max))
      throw new AnnouncementError("validation");
  }
  // Each supplied translation must be complete; one complete language is sufficient.
  if (
    !["en", "zh-TW"].some(
      (l) =>
        d.title[l as keyof LocaleText].trim() &&
        d.body[l as keyof LocaleText].trim(),
    ) ||
    ["en", "zh-TW"].some(
      (l) =>
        Boolean(d.title[l as keyof LocaleText].trim()) !==
        Boolean(d.body[l as keyof LocaleText].trim()),
    )
  )
    throw new AnnouncementError("validation");
  const cleanText = (v: LocaleText) => ({
    en: v.en.trim(),
    "zh-TW": v["zh-TW"].trim(),
  });
  return {
    id: d.id,
    title: cleanText(d.title),
    summary: cleanText(d.summary),
    body: cleanText(d.body),
    author: d.author.trim(),
    date: d.date,
    category: d.category,
    audience: d.audience,
    status: d.status,
    updatedAt: d.updatedAt,
  };
}
export function validateSnapshot(value: unknown, publicOnly = false): Snapshot {
  if (!value || typeof value !== "object")
    throw new AnnouncementError("corrupt");
  const s = value as Snapshot;
  if (s.schemaVersion !== 1) throw new AnnouncementError("version");
  if (
    !Number.isSafeInteger(s.revision) ||
    s.revision < 0 ||
    !Array.isArray(s.items) ||
    s.items.length > 100
  )
    throw new AnnouncementError("corrupt");
  try {
    const items = s.items.map(validateAnnouncement);
    if (
      new Set(items.map((item) => item.id)).size !== items.length ||
      (publicOnly &&
        items.some(
          (item) => item.audience !== "public" || item.status !== "published",
        ))
    )
      throw new AnnouncementError("corrupt");
    return { schemaVersion: 1, revision: s.revision, items };
  } catch {
    throw new AnnouncementError("corrupt");
  }
}
export function publicProjection(snapshot: Snapshot): Snapshot {
  const s = validateSnapshot(snapshot);
  return {
    ...s,
    items: s.items.filter(
      (item) => item.audience === "public" && item.status === "published",
    ),
  };
}
export function announcementArticle(item: Announcement): NewsArticle {
  const a = validateAnnouncement(item);
  if (a.audience !== "public" || a.status !== "published")
    throw new AnnouncementError("validation");
  const translated = (v: LocaleText): LocaleText => ({
    en: v.en || v["zh-TW"],
    "zh-TW": v["zh-TW"] || v.en,
  });
  const title = translated(a.title),
    body = translated(a.body),
    summary = translated({
      en: a.summary.en || body.en.replace(/\s+/g, " ").slice(0, 180),
      "zh-TW":
        a.summary["zh-TW"] || body["zh-TW"].replace(/\s+/g, " ").slice(0, 180),
    });
  const blocks = (s: string) =>
    s.split(/\n\s*\n/).map((text) => ({
      type: "paragraph" as const,
      text: { en: text, "zh-TW": text },
    }));
  return {
    id: "lab-" + a.id,
    slug: "lab-" + a.id,
    title,
    summary,
    body: { en: blocks(body.en), "zh-TW": blocks(body["zh-TW"]) },
    category: a.category,
    publishedAt: a.date + "T12:00:00+08:00",
    ...(a.author ? { author: { en: a.author, "zh-TW": a.author } } : {}),
    state: "published",
    visible: true,
    featured: false,
  };
}
