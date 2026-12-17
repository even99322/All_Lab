import { cleanup, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { routePaths } from "../../routes/routeDefinitions";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

describe("v0.2B public editorial pages", () => {
  it("presents About QEL with its verified institution and existing team content", () => {
    renderAt(routePaths.about);

    expect(
      screen.getByRole("heading", { level: 1, name: "關於 QEL" }),
    ).toBeInTheDocument();
    expect(screen.getByText("國立中正大學物理學系")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "研究團隊" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /認識教授與研究經歷/ }),
    ).toHaveAttribute("href", routePaths.professor);
    // About now covers the lab itself, without repeating the home page
    for (const name of ["研究方向", "實驗能力"])
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    // the lab's research areas, not the professor's interests
    expect(screen.getByText("腔體磁振子學")).toBeInTheDocument();
    expect(screen.getByText("例外點")).toBeInTheDocument();
    expect(screen.queryByText("超導量子位元")).toBeNull();
    expect(screen.getByText("R&S ZNA")).toBeInTheDocument();
    expect(document.querySelector(".about-lab .apparatus-preview")).toBeNull();
  });

  it("presents the six owner-requested concepts instead of pending draft examples", () => {
    renderAt(routePaths.research);

    expect(
      screen.getByRole("heading", { level: 1, name: "Research Areas" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("建議主題・等待審核")).not.toBeInTheDocument();
    expect(document.querySelectorAll(".research-index__item")).toHaveLength(6);
    // named in the index, the topic chips and the decorative orbit
    expect(screen.getAllByText("腔體磁振子學").length).toBeGreaterThan(0);
    expect(
      screen.getByRole("navigation", { name: "麵包屑導覽" }),
    ).toBeInTheDocument();
  });

  it("uses English labels and route copy when the saved locale is English", () => {
    window.localStorage.setItem("qel-language", "en");
    renderAt(routePaths.research);

    expect(
      screen.getByRole("heading", { level: 1, name: "Research Areas" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Cavity Magnonics" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Suggested label · awaiting review"),
    ).not.toBeInTheDocument();
    expect(document.documentElement).toHaveAttribute("lang", "en");
  });

  it("shows a purposeful empty state until a verified highlight is provided", () => {
    renderAt(routePaths.highlights);

    expect(
      screen.getByRole("heading", { level: 1, name: "論文與研究成果" }),
    ).toBeInTheDocument();
    expect(screen.getByText("目前尚無已發布的研究亮點")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "研究成果" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "論文書目" })).toBeVisible();
    expect(document.querySelectorAll(".highlight-card")).toHaveLength(0);
  });
});
