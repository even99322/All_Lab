import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../../test/render";
import { routePaths } from "../../routes/routeDefinitions";
import { alumniMembers, currentMembers } from "../../content/members";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

describe("v0.2C people and publications pages", () => {
  it.each([routePaths.pi, routePaths.professor])(
    "renders the same verified professor at %s with the authorized portrait and research photo",
    (path) => {
      window.localStorage.setItem("qel-theme-mode", "dark");
      renderAt(path);
      expect(
        screen.getByRole("heading", { level: 1, name: "示範教授" }),
      ).toBeVisible();
      expect(screen.getByText("助理教授")).toBeVisible();
      expect(screen.getByRole("heading", { name: "研究興趣" })).toBeVisible();
      expect(screen.getByRole("heading", { name: "學經歷" })).toBeVisible();
      expect(
        screen.getByRole("link", { name: /professor@example.edu/ }),
      ).toHaveAttribute("href", "mailto:professor@example.edu");
      expect(
        screen.getByRole("link", { name: /中正大學師資頁/ }),
      ).toHaveAttribute(
        "href",
        "https://physics.ccu.edu.tw/p/404-1077-17082.php?Lang=zh-tw",
      );
      expect(document.querySelector("main[data-person-id]")).toHaveAttribute(
        "data-person-id",
        "example-pi",
      );
      expect(
        screen.getByText("計畫主持人 / 教授", { selector: ".professor-role" }),
      ).toBeVisible();
      expect(
        screen.getByRole("img", { name: "示範教授的線稿肖像" }),
      ).toHaveAttribute("src", "/people/professor-portrait-dark.png");
      expect(
        screen.getByRole("img", { name: "示範教授與實驗室微波量測儀器" }),
      ).toHaveAttribute("src", "/people/professor-research.png");
      expect(
        screen.queryByText(/世界少有|全球唯一|Profile pending|個人介紹待補/),
      ).toBeNull();
    },
  );

  it("uses the separate light portrait when the site theme resolves to light", () => {
    window.localStorage.setItem("qel-theme-mode", "light");
    renderAt(routePaths.professor);
    expect(
      screen.getByRole("img", { name: "示範教授的線稿肖像" }),
    ).toHaveAttribute("src", "/people/professor-portrait-light.png");
  });

  it("retains five groups and shows the explicitly supplied undergraduate identity", () => {
    renderAt(routePaths.people);
    expect(
      screen.getByRole("heading", { level: 1, name: "成員與校友" }),
    ).toBeVisible();
    const navigation = screen.getByRole("navigation", { name: "成員分類" });
    for (const [name, id] of [
      ["博士後研究員", "postdoc"],
      ["博士生", "phd"],
      ["碩士生", "master"],
      ["大學生", "undergraduate"],
      ["校友", "alumni"],
    ]) {
      expect(screen.getByRole("region", { name })).toBeInTheDocument();
      expect(within(navigation).getByRole("link", { name })).toHaveAttribute(
        "href",
        "#" + id,
      );
    }
    expect(
      document.querySelectorAll("[data-profile-placeholder]"),
    ).toHaveLength(0);
    expect(
      document.querySelectorAll(".personnel-directory .member-card"),
    ).toHaveLength(0);
    expect(
      document.querySelectorAll(
        ".personnel-directory img:not([data-portrait-placeholder])",
      ),
    ).toHaveLength(
      [...currentMembers, ...alumniMembers].filter(
        (m) => m.content["zh-TW"].portrait,
      ).length,
    );
    expect(document.querySelectorAll(".alumni-badge img")).toHaveLength(
      alumniMembers.filter((m) => m.content["zh-TW"].portrait).length,
    );
    expect(
      within(screen.getByRole("region", { name: "大學生" })).getByRole("img", {
        name: "範例甲",
      }),
    ).toHaveAttribute("src", "/people/example-member.png");
    expect(
      screen.getByRole("link", { name: /認識主持人／教授/ }),
    ).toHaveAttribute("href", routePaths.professor);
  });

  it("renders the live bibliography with source and research filters", () => {
    renderAt(routePaths.publications);
    expect(
      screen.getByRole("heading", { level: 1, name: "論文與研究成果" }),
    ).toBeVisible();
    const form = screen.getByRole("form", { name: "尋找論文" });
    expect(
      within(form).getByRole("searchbox", { name: "題目、作者或 DOI" }),
    ).toBeInTheDocument();
    expect(
      within(form).getByRole("combobox", { name: "研究領域" }),
    ).toHaveValue("all");
    expect(screen.getAllByRole("article")).toHaveLength(12);
    expect(screen.getByRole("button", { name: /領域論文/ })).toBeVisible();
    expect(
      within(form).getByRole("button", { name: "清除篩選" }),
    ).toBeDisabled();
  });
  it("combines source and search filters and restores results", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.publications);
    const form = screen.getByRole("form", { name: "尋找論文" });
    const search = within(form).getByRole("searchbox", {
      name: "題目、作者或 DOI",
    });
    await user.type(search, "not-a-real-publication-92837");
    expect(screen.getByText("沒有符合條件的論文")).toBeVisible();
    await user.click(within(form).getByRole("button", { name: "清除篩選" }));
    expect(search).toHaveValue("");
    expect(screen.getAllByRole("article")).toHaveLength(12);
    await user.click(screen.getByRole("button", { name: /QEL 畢業論文/ }));
    expect(screen.getByText("等待第一份公開畢業論文書目。")).toBeVisible();
    // the public site never links into the lab workspace
    expect(document.querySelector('main a[href^="/workspace"]')).toBeNull();
    expect(screen.getByRole("combobox", { name: "學位分類" })).toBeVisible();
  });
  it("localizes the bibliography without translating original paper titles", () => {
    localStorage.setItem("qel-language", "en");
    renderAt(routePaths.publications);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Publications & Research",
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("form", { name: "Find a publication" }),
    ).toBeVisible();
    expect(
      screen.getByRole("searchbox", { name: "Title, author or DOI" }),
    ).toBeVisible();
    expect(screen.getAllByRole("article")).toHaveLength(12);
    expect(document.title).toBe("Publications & Research | QEL");
  });
});
