import { describe, expect, it } from "vitest";
import { selectDisplayableContent } from "./visibility";
import type { ContentRecord } from "./schema/content";

const records: readonly ContentRecord<{ title: string }>[] = [
  {
    id: "pending",
    state: "pending",
    visible: true,
    displayOrder: 1,
    content: { "zh-TW": { title: "待補" }, en: { title: "Pending" } },
  },
  {
    id: "draft",
    state: "draft",
    visible: true,
    displayOrder: 2,
    content: { "zh-TW": { title: "草稿" }, en: { title: "Draft" } },
  },
  {
    id: "verified",
    state: "verified",
    visible: true,
    displayOrder: 3,
    content: { "zh-TW": { title: "已核實" }, en: { title: "Verified" } },
  },
  {
    id: "published",
    state: "published",
    visible: true,
    displayOrder: 4,
    content: { "zh-TW": { title: "已發布" }, en: { title: "Published" } },
  },
  {
    id: "hidden",
    state: "published",
    visible: false,
    displayOrder: 5,
    content: { "zh-TW": { title: "隱藏" }, en: { title: "Hidden" } },
  },
];

describe("content visibility policy", () => {
  it("allows only visible verified or published records in production mode", () => {
    expect(
      selectDisplayableContent(records, false).map(({ id }) => id),
    ).toEqual(["verified", "published"]);
  });

  it("allows clearly labeled pending/draft records in development preview", () => {
    expect(selectDisplayableContent(records, true).map(({ id }) => id)).toEqual(
      ["pending", "draft", "verified", "published"],
    );
  });
});
