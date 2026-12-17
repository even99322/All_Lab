import { describe, expect, it } from "vitest";
import {
  filterPublicResources,
  isSafeResourceDestination,
  type ResourceFilters,
} from "./resourceFilters";
import type { PublicResource } from "./schema/resource";

const records: PublicResource[] = [
  {
    id: "guide",
    title: { "zh-TW": "研究指南", en: "Research guide" },
    description: { "zh-TW": "公開教程", en: "Public tutorial" },
    category: "guide",
    type: "document",
    destination: "https://example.org/guide.pdf",
    fileFormat: "PDF",
    lastUpdated: "2026-02-01",
    visibility: "public",
    state: "published",
    visible: true,
  },
  {
    id: "recent-guide",
    title: { "zh-TW": "其他指南", en: "Zeta guide" },
    description: { "zh-TW": "公開指南", en: "Public reference" },
    category: "guide",
    type: "document",
    fileFormat: "PDF",
    lastUpdated: "2026-05-01",
    visibility: "public",
    state: "published",
    visible: true,
  },
  {
    id: "internal",
    title: { "zh-TW": "內部 SOP", en: "Internal SOP" },
    description: { "zh-TW": "私有文件", en: "Private document" },
    category: "guide",
    type: "document",
    visibility: "internal",
    state: "published",
    visible: true,
  },
  {
    id: "pending",
    title: { "zh-TW": "待審教學", en: "Pending tutorial" },
    description: { "zh-TW": "未發布", en: "Not published" },
    category: "tutorial",
    type: "video",
    visibility: "public",
    state: "pending",
    visible: true,
  },
];

describe("public resource filters", () => {
  it("filters by localized query, category, type, and sort while excluding private records", () => {
    const filters: ResourceFilters = {
      keyword: "research",
      category: "guide",
      type: "document",
      sort: "title",
    };
    expect(
      filterPublicResources(records, filters, "en").map((record) => record.id),
    ).toEqual(["guide"]);
    expect(
      filterPublicResources(records, { ...filters, keyword: "研究" }, "zh-TW"),
    ).toHaveLength(1);
    expect(
      filterPublicResources(records, { ...filters, keyword: "secret" }, "en"),
    ).toHaveLength(0);
  });

  it("sorts public resources by update date or localized title", () => {
    const filters: ResourceFilters = {
      keyword: "",
      category: "all",
      type: "all",
      sort: "updated",
    };
    expect(
      filterPublicResources(records, filters, "en").map((item) => item.id),
    ).toEqual(["recent-guide", "guide"]);
    expect(
      filterPublicResources(records, { ...filters, sort: "title" }, "en").map(
        (item) => item.id,
      ),
    ).toEqual(["guide", "recent-guide"]);
  });

  it("only enables safe HTTPS destinations without embedded credentials", () => {
    expect(isSafeResourceDestination("https://example.org/file.pdf")).toBe(
      true,
    );
    expect(isSafeResourceDestination("javascript:alert(1)")).toBe(false);
    expect(isSafeResourceDestination("http://example.org")).toBe(false);
    expect(isSafeResourceDestination("https://user:pass@example.org")).toBe(
      false,
    );
    expect(isSafeResourceDestination(undefined)).toBe(false);
  });
});
