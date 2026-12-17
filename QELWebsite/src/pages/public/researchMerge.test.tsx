import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { useLocation } from "react-router-dom";
import { renderAt } from "../../test/render";
import { AppRoutes } from "../../routes/AppRoutes";
import {
  getPageDefinition,
  PUBLIC_NAV_GROUPS,
  PUBLIC_PAGES,
} from "../../routes/routeDefinitions";

function Location() {
  const location = useLocation();
  return (
    <output data-testid="location">
      {location.pathname}
      {location.search}
      {location.hash}
    </output>
  );
}
function renderPage(path: string) {
  return renderAt(
    path,
    <>
      <AppRoutes />
      <Location />
    </>,
  );
}
afterEach(() => {
  cleanup();
  localStorage.clear();
});

it("has one combined navigation/search destination and keeps research areas separate", () => {
  expect(
    PUBLIC_PAGES.map((page) => page.path as string).includes("/highlights"),
  ).toBe(false);
  const group = PUBLIC_NAV_GROUPS.find((item) => item.id === "research")!;
  expect(group.pages.map((item) => item.path)).toEqual([
    "/research",
    "/publications",
    "/research/experimental-setup",
  ]);
  expect(getPageDefinition("/highlights/")?.id).toBe("publications");
  expect(getPageDefinition("/research")?.id).toBe("research");
  renderPage("/publications");
  const footer = document.querySelector(
    "footer.editorial-footer",
  )! as HTMLElement;
  expect(
    within(footer).getByRole("link", { name: "論文與研究成果" }),
  ).toHaveAttribute("href", "/publications");
  expect(footer.querySelector('a[href="/highlights"]')).toBeNull();
});
it("redirects old bookmarks without dropping query/hash, and preserves thesis scope when switching", async () => {
  const user = userEvent.setup();
  renderPage("/highlights?source=theses&ref=bookmark#saved");
  expect(screen.getByTestId("location")).toHaveTextContent(
    "/publications?source=theses&ref=bookmark&view=highlights#saved",
  );
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    "論文與研究成果",
  );
  expect(screen.getByRole("tab", { name: "研究成果" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(screen.getByText("目前尚無已發布的研究亮點")).toBeVisible();
  expect(
    screen.queryByRole("form", { name: "尋找論文" }),
  ).not.toBeInTheDocument();
  await user.click(screen.getByRole("tab", { name: "論文書目" }));
  expect(screen.getByRole("combobox", { name: "學位分類" })).toBeVisible();
  expect(screen.getByTestId("location")).toHaveTextContent(
    "source=theses&ref=bookmark",
  );
});
it("supports keyboard tabs and restores the bibliography search after returning", async () => {
  const user = userEvent.setup();
  renderPage("/publications?ref=keep");
  const search = screen.getByRole("searchbox", { name: "題目、作者或 DOI" });
  await user.type(search, "not-a-real-publication-92837");
  const bibliography = screen.getByRole("tab", { name: "論文書目" });
  bibliography.focus();
  await user.keyboard("{ArrowRight}");
  const highlights = screen.getByRole("tab", { name: "研究成果" });
  expect(highlights).toHaveFocus();
  expect(highlights).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("tabpanel")).toHaveAttribute(
    "aria-labelledby",
    highlights.id,
  );
  await user.keyboard("{Home}");
  expect(bibliography).toHaveFocus();
  expect(
    screen.getByRole("searchbox", { name: "題目、作者或 DOI" }),
  ).toHaveValue("not-a-real-publication-92837");
  expect(screen.getByText("沒有符合條件的論文")).toBeVisible();
  await user.click(screen.getByRole("button", { name: /領域論文/ }));
  expect(screen.getByTestId("location")).toHaveTextContent(
    "ref=keep&source=global",
  );
  expect(screen.getAllByRole("article")).toHaveLength(12);
  bibliography.focus();
  await user.keyboard("{End}{ArrowLeft}");
  expect(bibliography).toHaveFocus();
});
it("shows English metadata and sections from a direct highlights link", () => {
  localStorage.setItem("qel-language", "en");
  renderPage("/publications?view=highlights");
  expect(document.title).toBe("Publications & Research | QEL");
  expect(
    screen.getByRole("heading", { level: 1, name: "Publications & Research" }),
  ).toBeVisible();
  expect(
    screen.getByRole("tab", { name: "Research highlights" }),
  ).toHaveAttribute("aria-selected", "true");
  expect(screen.getByText("No highlights have been published")).toBeVisible();
});
