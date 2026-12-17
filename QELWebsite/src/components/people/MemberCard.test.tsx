import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { PersonRecord } from "../../content/schema/people";
import { renderAt } from "../../test/render";
import { MemberCard } from "./MemberCard";

const fixture: PersonRecord = {
  id: "test-fixture-only",
  state: "published",
  displayOrder: 1,
  visible: true,
  group: "postdoc",
  content: {
    "zh-TW": {
      name: { "zh-TW": "測試姓名", en: "Fixture Name" },
      role: { "zh-TW": "研究人員", en: "Researcher" },
      biography: { "zh-TW": "測試資料", en: "Fixture only" },
      researchInterests: [{ "zh-TW": "測試興趣", en: "Fixture topic" }],
      joinedYear: 2020,
      links: [
        {
          label: { "zh-TW": "安全連結", en: "Safe profile" },
          href: "https://example.org/profile",
        },
        {
          label: { "zh-TW": "不安全連結", en: "Unsafe profile" },
          href: "javascript:alert(1)",
        },
      ],
    },
    en: {
      name: { "zh-TW": "測試姓名", en: "Fixture Name" },
      role: { "zh-TW": "研究人員", en: "Researcher" },
      biography: { "zh-TW": "測試資料", en: "Fixture only" },
      researchInterests: [{ "zh-TW": "測試興趣", en: "Fixture topic" }],
      joinedYear: 2020,
      links: [
        {
          label: { "zh-TW": "安全連結", en: "Safe profile" },
          href: "https://example.org/profile",
        },
        {
          label: { "zh-TW": "不安全連結", en: "Unsafe profile" },
          href: "javascript:alert(1)",
        },
      ],
    },
  },
};

describe("MemberCard", () => {
  it("renders optional profile content and excludes unsafe external links", () => {
    renderAt("/people", <MemberCard record={fixture} />);

    expect(
      screen.getByRole("heading", { name: "測試姓名" }),
    ).toBeInTheDocument();
    expect(screen.getByText("研究人員")).toBeInTheDocument();
    expect(screen.getByText("測試資料")).toBeInTheDocument();
    expect(screen.getByText("測試興趣")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /安全連結/ })).toHaveAttribute(
      "href",
      "https://example.org/profile",
    );
    expect(screen.queryByRole("link", { name: /不安全連結/ })).toBeNull();
    expect(
      screen.getByRole("img", { name: "個人照片 · 圖片待補" }),
    ).toBeInTheDocument();
  });
});
