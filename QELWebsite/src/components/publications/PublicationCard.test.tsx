import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { PublicationRecord } from "../../content/schema/publication";
import { renderAt } from "../../test/render";
import { PublicationCard } from "./PublicationCard";

const fixture: PublicationRecord = {
  id: "fixture-only",
  state: "published",
  displayOrder: 1,
  visible: true,
  content: {
    "zh-TW": {
      title: { "zh-TW": "僅供測試的論文題名", en: "Fixture publication title" },
      authors: ["測試作者"],
      venue: "測試期刊",
      year: 2024,
      doi: "10.1234/fixture.2024",
      abstract: { "zh-TW": "測試摘要。", en: "Fixture abstract." },
      type: "journal",
    },
    en: {
      title: { "zh-TW": "僅供測試的論文題名", en: "Fixture publication title" },
      authors: ["Fixture Author"],
      venue: "Fixture Journal",
      year: 2024,
      doi: "10.1234/fixture.2024",
      abstract: { "zh-TW": "測試摘要。", en: "Fixture abstract." },
      type: "journal",
    },
  },
};

describe("PublicationCard", () => {
  it("renders structured citation details and a safe DOI source link", () => {
    renderAt("/publications", <PublicationCard record={fixture} />);

    expect(
      screen.getByRole("heading", { name: "僅供測試的論文題名" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/測試作者/)).toBeInTheDocument();
    expect(screen.getByText(/測試期刊/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /開啟論文來源/ })).toHaveAttribute(
      "href",
      "https://doi.org/10.1234/fixture.2024",
    );
    expect(screen.getByText("僅供測試的論文題名")).toBeInTheDocument();
  });
});
