import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";

vi.mock("../../content/placeholders/research", () => ({
  researchAreas: [],
  researchHighlights: [
    {
      id: "confirmed",
      visible: true,
      state: "verified",
      displayOrder: 1,
      content: {
        "zh-TW": {
          title: "Confirmed fixture result",
          summary: "Approved fixture summary",
        },
        en: {
          title: "Confirmed fixture result",
          summary: "Approved fixture summary",
        },
      },
    },
    {
      id: "hidden",
      visible: false,
      state: "verified",
      displayOrder: 2,
      content: {
        "zh-TW": { title: "Hidden fixture", summary: "Must stay hidden" },
        en: { title: "Hidden fixture", summary: "Must stay hidden" },
      },
    },
  ],
}));
afterEach(() => {
  cleanup();
  localStorage.clear();
});
it("renders existing approved highlights inside the merged page without promoting hidden records", () => {
  renderAt("/publications?view=highlights");
  const panel = screen.getByRole("tabpanel");
  expect(
    within(panel).getByRole("heading", { name: "Confirmed fixture result" }),
  ).toBeVisible();
  expect(within(panel).getByText("Approved fixture summary")).toBeVisible();
  expect(screen.queryByText("Hidden fixture")).not.toBeInTheDocument();
  expect(
    screen.queryByText("目前尚無已發布的研究亮點"),
  ).not.toBeInTheDocument();
  for (const tab of screen.getAllByRole("tab")) {
    expect(
      document.getElementById(tab.getAttribute("aria-controls")!),
    ).not.toBeNull();
  }
});
