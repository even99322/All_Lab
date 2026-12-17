import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { ResearchResourcesPage } from "../research-resources/ResearchResourcesPage";

vi.mock("../research-resources/approved-bibliography.json", () => ({
  default: {
    format: "qel-approved-thesis-bibliography",
    version: 1,
    records: [
      {
        id: "approved-fixture",
        title: "Approved linkage fixture",
        author: "QA author",
        degree: "master",
        date: "2025",
        consentedAt: "2026-10-16T00:00:00.000Z",
        publishedAt: "2026-10-16T01:00:00.000Z",
      },
    ],
  },
}));
afterEach(() => {
  cleanup();
  localStorage.clear();
});
it("uses one approved registry in public and workspace lists without exposing a PDF", async () => {
  const publicView = renderAt("/publications?source=theses");
  const entry = await screen.findByRole("article", {
    name: "Approved linkage fixture",
  });
  expect(entry).toHaveTextContent("QA author");
  expect(entry.querySelector("a")).toBeNull();
  publicView.unmount();
  renderAt("/workspace/resources", <ResearchResourcesPage />);
  expect(
    await screen.findByRole("heading", { name: "Approved linkage fixture" }),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: /閱讀 PDF/ })).toBeNull();
});
