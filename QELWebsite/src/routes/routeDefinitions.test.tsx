import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { IDBFactory } from "fake-indexeddb";
import { resources } from "../i18n/resources";
import { translate } from "../i18n/translate";
import { renderAt } from "../test/render";
import {
  getPageDefinition,
  PAGE_DEFINITIONS,
  PUBLIC_PAGES,
  routePaths,
  WORKSPACE_PAGES,
} from "./routeDefinitions";

vi.mock("../features/instrument-studio/InstrumentModel", () => ({
  InstrumentModel: () => <div data-testid="shared-model" />,
}));

vi.mock("../features/instrument-studio/GS200Model", () => ({
  GS200Model: () => <div data-testid="gs200-model" />,
}));

vi.mock("../features/instrument-studio/ZNAModel", () => ({
  ZNAModel: () => <div data-testid="zna-model" />,
}));

beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("central route definitions", () => {
  it("covers the public pages, experimental setup, and twelve workspace destinations with unique paths", () => {
    expect(PUBLIC_PAGES).toHaveLength(9);
    expect(WORKSPACE_PAGES).toHaveLength(16);
    expect(new Set(PAGE_DEFINITIONS.map((page) => page.path)).size).toBe(25);
    expect(PAGE_DEFINITIONS.map((page) => page.path)).toContain(
      routePaths.workspaceAdministration,
    );
  });

  it("restores the workspace research archive without changing public resources", async () => {
    expect(PAGE_DEFINITIONS.map((page) => page.path)).toContain(
      routePaths.workspaceResources,
    );
    renderAt(routePaths.workspaceResources);
    expect(
      await screen.findByRole("heading", { name: "研究資源", level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "研究資源" })).toHaveAttribute(
      "href",
      routePaths.workspaceResources,
    );
    await waitFor(() => expect(document.title).toBe("研究資源 | QEL"));
  });

  it("keeps accessible workspace destinations when the desktop rail is collapsed", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.workspaceDashboard);
    await user.click(screen.getByRole("button", { name: "收合導覽列" }));
    expect(screen.getByRole("button", { name: "展開導覽列" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    const navigation = screen.getByRole("navigation", {
      name: translate("navigation.workspaceLabel", "zh-TW"),
    });
    expect(
      within(navigation).getByRole("link", { name: "軟體與程式" }),
    ).toHaveAttribute("href", routePaths.workspaceSoftware);
    await user.click(screen.getByRole("button", { name: "展開導覽列" }));
    expect(screen.getByRole("button", { name: "收合導覽列" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("normalizes trailing slashes and returns no metadata for unknown paths", () => {
    expect(getPageDefinition("/research/")?.id).toBe("research");
    expect(getPageDefinition("/professor/")?.id).toBe("pi");
    expect(getPageDefinition("/news/verified-story")?.id).toBe("news");
    expect(getPageDefinition("/not-a-page")).toBeUndefined();
  });

  it("provides a translated title and description for every route", () => {
    for (const page of PAGE_DEFINITIONS) {
      for (const locale of ["zh-TW", "en"] as const) {
        expect(translate(page.titleKey, locale)).not.toContain("[missing:");
        expect(translate(page.descriptionKey, locale)).not.toContain(
          "[missing:",
        );
        expect(Object.keys(resources[locale])).toEqual(
          Object.keys(resources.en),
        );
      }
    }
  });

  it.each(PUBLIC_PAGES.slice(1))(
    "renders public route $path at its centralized path",
    async (page) => {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockRejectedValue(new TypeError("offline")),
      );
      renderAt(page.path);
      expect(
        await screen.findByRole("heading", {
          level: 1,
          name:
            page.id === "pi"
              ? "示範教授"
              : page.id === "research"
                ? "Research Areas"
                : translate(
                    page.id === "news"
                      ? "newsPage.headline"
                      : page.id === "contact"
                        ? "contactPage.headline"
                        : page.titleKey,
                    "zh-TW",
                  ),
        }),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("navigation", {
          name: translate("navigation.breadcrumbLabel", "zh-TW"),
        }),
      ).toBeInTheDocument();
    },
  );

  it("renders the News index with a real filter form and confirmed quantum empty state", async () => {
    renderAt(routePaths.news);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("newsPage.headline", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("searchbox", {
        name: translate("newsPage.search", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(await screen.findByText("目前暫無消息與公告。")).toBeInTheDocument();
    expect(document.title).toBe(
      `${translate("public.page.news.title", "zh-TW")} | QEL`,
    );
  });

  it("distinguishes the confirmed empty index from filtered empty results and resets controls", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.news);
    const search = await screen.findByRole("searchbox", {
      name: translate("newsPage.search", "zh-TW"),
    });
    await user.type(search, "no matching announcement");
    expect(
      screen.getByRole("heading", {
        name: translate("newsPage.filteredTitle", "zh-TW"),
      }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", {
        name: translate("newsPage.reset", "zh-TW"),
      }),
    );
    expect(await screen.findByText("目前暫無消息與公告。")).toBeInTheDocument();
    expect(search).toHaveValue("");
  });

  it("provides a not-found state for an unpublished or unknown news slug", async () => {
    renderAt(`${routePaths.news}/unpublished-story`);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("newsPage.articleUnavailable", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", {
        name: new RegExp(translate("newsPage.backToNews", "zh-TW")),
      }),
    ).toHaveAttribute("href", routePaths.news);
    await waitFor(() =>
      expect(document.title).toBe(
        `${translate("newsPage.articleUnavailable", "zh-TW")} | QEL`,
      ),
    );
  });

  it.each(WORKSPACE_PAGES)(
    "renders $id workspace page with its working module and navigation",
    async (page) => {
      const { unmount } = renderAt(page.path);
      expect(
        await screen.findByRole(
          "heading",
          {
            level: 1,
            name: translate(
              page.id === "video" ? "videoPage.headline" : page.titleKey,
              "zh-TW",
            ),
          },
          { timeout: 5000 },
        ),
      ).toBeInTheDocument();
      expect(
        await screen.findByText(
          page.id === "dashboard"
            ? translate("overview.networkNote", "zh-TW")
            : page.id === "interactiveLab"
              ? "需要授權成員身分"
              : page.id === "equipment"
                ? "教學模擬 · 無實機連線"
                : page.id === "software"
                  ? translate("softwarePage.accessNotice", "zh-TW")
                  : page.id === "resources"
                    ? "雲端儲存待串接"
                    : page.id === "video"
                      ? translate("videoPage.youtubeOnly", "zh-TW")
                      : page.id === "academy" ||
                          page.id === "workstations" ||
                          page.id === "settings"
                        ? "LOCAL PROTOTYPE"
                        : page.id === "announcements"
                          ? translate("announcements.prototype", "zh-TW")
                          : page.id === "alumni"
                            ? "可編輯：校友卡片"
                            : page.id === "storage"
                              ? "QEL / STORAGE"
                              : page.id === "members" ||
                                  page.id === "graduation"
                                ? "本機預覽：白名單與帳號密碼由登入後端（學長）負責。接上之前，這裡的修改只存在這個瀏覽器。"
                                : page.id === "alumniRestore"
                                  ? "本機預覽：在共用後端完成前，版本紀錄來自這個瀏覽器。"
                                  : translate("workspace.authNotice", "zh-TW"),
        ),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("navigation", {
          name: translate("navigation.workspaceLabel", "zh-TW"),
        }),
      ).toBeInTheDocument();
      unmount();
    },
  );

  it("updates page title and description with the active locale", async () => {
    window.localStorage.setItem("qel-language", "en");
    renderAt(routePaths.publications);
    await waitFor(() => {
      expect(document.title).toBe("Publications & Research | QEL");
    });
    expect(document.querySelector('meta[name="description"]')).toHaveAttribute(
      "content",
      translate("public.page.publications.description", "en"),
    );
    expect(document.documentElement).toHaveAttribute("lang", "en");
  });

  it("opens route search, filters metadata, and navigates to a matching page", async () => {
    window.localStorage.setItem("qel-language", "en");
    const user = userEvent.setup();
    renderAt(routePaths.home);
    await user.click(
      screen.getByRole("button", {
        name: translate("navigation.searchOpen", "en"),
      }),
    );
    const input = screen.getByRole("searchbox", {
      name: translate("navigation.searchLabel", "en"),
    });
    expect(input).toHaveFocus();
    await user.type(input, "Research Areas");
    const results = screen.getByRole("list", {
      name: translate("navigation.searchResults", "en"),
    });
    const result = within(results).getByRole("link", {
      name: /Research Areas/,
    });
    expect(result).toHaveAttribute("href", routePaths.research);
    await user.click(result);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("public.page.research.title", "en"),
      }),
    ).toBeInTheDocument();
    expect(document.title).toBe("Research Areas | QEL");
  });

  it("shows an empty search state and closes with Escape", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.home);
    const trigger = screen.getByRole("button", {
      name: translate("navigation.searchOpen", "zh-TW"),
    });
    await user.click(trigger);
    const input = screen.getByRole("searchbox", {
      name: translate("navigation.searchLabel", "zh-TW"),
    });
    await user.type(input, "no-such-page-zz");
    expect(
      screen.getByRole("heading", {
        name: translate("navigation.searchNoResultsTitle", "zh-TW"),
      }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", {
        name: translate("navigation.searchClear", "zh-TW"),
      }),
    );
    expect(
      screen.queryByRole("heading", {
        name: translate("navigation.searchNoResultsTitle", "zh-TW"),
      }),
    ).not.toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(trigger).toHaveFocus();
    expect(trigger).toHaveAttribute("aria-expanded", "false");
  });

  it("opens public navigation groups with the keyboard and marks the active route", async () => {
    const user = userEvent.setup();
    renderAt(routePaths.about);
    const group = document.querySelector<HTMLElement>(
      ".primary-nav__group > .primary-nav__trigger",
    );
    expect(group).not.toBeNull();
    group?.focus();
    await user.keyboard("{Enter}");
    const primaryNavigation = screen.getByRole("navigation", {
      name: translate("navigation.primaryLabel", "zh-TW"),
    });
    const aboutLink = within(primaryNavigation).getByRole("link", {
      name: translate("public.page.about.title", "zh-TW"),
    });
    expect(aboutLink).toHaveAttribute("aria-current", "page");
  });
});
