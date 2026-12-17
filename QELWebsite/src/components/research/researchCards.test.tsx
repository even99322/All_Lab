import { cleanup, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { ResearchHighlightRecord } from "../../content/schema/research";
import { routePaths } from "../../routes/routeDefinitions";
import { renderAt } from "../../test/render";
import { HighlightCard } from "./HighlightCard";
import { ResearchFeature } from "./ResearchFeature";

const highlight: ResearchHighlightRecord = {
  id: "verified-example",
  state: "published",
  visible: true,
  displayOrder: 1,
  content: {
    "zh-TW": {
      title: "已核實的研究故事",
      summary: "摘要連結至正式發布的研究來源。",
      category: "研究亮點",
      year: 2026,
    },
    en: {
      title: "A verified research story",
      summary: "The summary points to an approved research source.",
      category: "Research highlight",
      year: 2026,
    },
  },
};

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

describe("research story components", () => {
  it("renders a featured published story with its source category and year", () => {
    renderAt(routePaths.highlights, <ResearchFeature record={highlight} />);

    expect(
      screen.getByRole("heading", { level: 2, name: "已核實的研究故事" }),
    ).toBeInTheDocument();
    expect(screen.getByText("已發布")).toBeInTheDocument();
    expect(screen.getByText("研究亮點")).toBeInTheDocument();
    expect(screen.getByText("2026")).toBeInTheDocument();
  });

  it("renders a secondary card with the active language and image placeholder", () => {
    window.localStorage.setItem("qel-language", "en");
    renderAt(routePaths.highlights, <HighlightCard record={highlight} />);

    expect(
      screen.getByRole("heading", { name: "A verified research story" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Published")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /Research highlight image/ }),
    ).toBeInTheDocument();
  });
});
