import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { App } from "./App";
import { AppErrorBoundary } from "../components/feedback/AppErrorBoundary";
import { I18nProvider } from "../i18n/I18nProvider";
import { renderAt } from "../test/render";
import { translate } from "../i18n/translate";
import { resources } from "../i18n/resources";

const tokenStyles = readFileSync("src/styles/tokens.css", "utf8");
const globalStyles = readFileSync("src/styles/global.css", "utf8");

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

function healthResponse() {
  return {
    ok: true,
    json: async () => ({
      status: "ok",
      service: "qel-lab-academy",
      api_version: "v1",
    }),
  };
}

describe("application routes and layouts", () => {
  it("shows a translated generic fallback when a descendant crashes", () => {
    window.localStorage.setItem("qel-language", "zh-TW");
    vi.spyOn(console, "error").mockImplementation(() => {});
    function CrashingChild(): never {
      throw new Error("sensitive internal failure details");
    }

    render(
      <I18nProvider>
        <AppErrorBoundary>
          <CrashingChild />
        </AppErrorBoundary>
      </I18nProvider>,
    );

    expect(screen.getByRole("alert")).toBeVisible();
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "發生未預期的錯誤",
      }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/sensitive internal failure details/)).toBeNull();
  });

  it("mounts the complete application and renders the public page", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(healthResponse()));
    render(<App />);
    expect(document.documentElement.lang).toBe("en");
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("site.heroTitle", "en"),
      }),
    ).toBeVisible();
  });

  it("renders the public placeholder with accessible navigation and API success", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(healthResponse()));
    renderAt("/");
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: translate("site.heroTitle", "zh-TW"),
      }),
    ).toBeVisible();
    const navigation = screen.getByRole("navigation", {
      name: translate("navigation.primaryLabel", "zh-TW"),
    });
    expect(
      within(navigation).getByRole("link", {
        name: translate("public.workspaceLink", "zh-TW"),
      }),
    ).toHaveAttribute("href", "/workspace");
    expect(
      await within(
        screen.getByRole("region", {
          name: translate("public.healthHeading", "zh-TW"),
        }),
      ).findByRole("status"),
    ).toHaveTextContent(translate("public.healthAvailable", "zh-TW"));
  });

  it("provides named icon shortcuts that navigate to completed content", async () => {
    const user = userEvent.setup();
    renderAt("/");
    const shortcuts = screen.getByRole("navigation", {
      name: translate("public.exploreLabel", "zh-TW"),
    });
    // public shortcuts stay on the public site; the workspace is reached
    // only from the header entry or the account menu
    expect(within(shortcuts).getAllByRole("link")).toHaveLength(2);
    expect(
      within(shortcuts).queryByRole("link", {
        name: translate("public.workspaceLink", "zh-TW"),
      }),
    ).toBeNull();
    const professor = within(shortcuts).getByRole("link", {
      name: translate("public.page.pi.title", "zh-TW"),
    });
    expect(professor.querySelector("svg")).toHaveAttribute(
      "aria-hidden",
      "true",
    );
    await user.click(professor);
    expect(
      await screen.findByRole("heading", { level: 1, name: "示範教授" }),
    ).toBeVisible();
  });

  it("keeps the homepage usable when the API is unavailable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Network unavailable")),
    );
    renderAt("/");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: translate("site.heroTitle", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(
      await within(
        screen.getByRole("region", {
          name: translate("public.healthHeading", "zh-TW"),
        }),
      ).findByRole("status"),
    ).toHaveTextContent(translate("public.healthUnavailable", "zh-TW"));
  });

  it("integrates verified people and completed learning without empty editorial sections", () => {
    window.localStorage.setItem("qel-language", "zh-TW");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    renderAt("/");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: translate("site.heroTitle", "zh-TW"),
      }),
    ).toBeVisible();
    // the professor block moved to About; home links there instead
    expect(screen.queryByRole("heading", { name: "示範教授" })).toBeNull();
    expect(screen.getByRole("link", { name: /認識 QEL/ })).toHaveAttribute(
      "href",
      "/about",
    );
    // the learning-resources block was removed: the public home page
    // never links into the lab workspace
    expect(
      screen.queryByRole("heading", {
        name: translate("overview.homeLearningTitle", "zh-TW"),
      }),
    ).toBeNull();
    expect(document.querySelector('main a[href^="/workspace"]')).toBeNull();
    expect(
      screen.getByRole("heading", {
        name: translate("site.contactTitle", "zh-TW"),
      }),
    ).toBeVisible();
    expect(
      screen.queryByText(translate("site.proposedLabel", "zh-TW")),
    ).toBeNull();
    expect(
      screen.queryByText(translate("site.publicationsPending", "zh-TW")),
    ).toBeNull();
    expect(screen.queryAllByRole("img", { name: /圖片待補/ })).toHaveLength(0);
    const hero = screen.getByRole("region", {
      name: translate("site.heroTitle", "zh-TW"),
    });
    expect(
      within(hero).getByRole("link", {
        name: new RegExp(translate("site.heroPrimary", "zh-TW")),
      }),
    ).toHaveAttribute("href", "/research/experimental-setup");
  });

  it("switches the new homepage copy without changing its route or theme", async () => {
    window.localStorage.setItem("qel-language", "zh-TW");
    window.localStorage.setItem("qel-theme-mode", "system");
    const user = userEvent.setup();
    renderAt("/");
    const languageGroup = screen.getByRole("group", {
      name: translate("common.languageLabel", "zh-TW"),
    });
    const english = within(languageGroup).getByRole("button", {
      name: translate("common.languageEnglish", "zh-TW"),
    });
    await user.click(english);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: translate("site.heroTitle", "en"),
      }),
    ).toBeVisible();
    expect(window.location.pathname).toBe("/");
    // the re-created title lines must be revealed, not left hidden under their masks
    await waitFor(() => {
      const lines = document.querySelectorAll("#home-title .home-mask");
      expect(lines.length).toBeGreaterThan(0);
      lines.forEach((line) => expect(line).toHaveClass("is-in"));
    });
    const appearance = within(
      screen.getByRole("group", {
        name: translate("common.appearanceLabel", "en"),
      }),
    ).getByRole("button");
    expect(appearance).toHaveAttribute("data-theme-mode", "system");
    expect(english).toHaveAttribute("aria-pressed", "true");
  });

  it("shows an API loading status while the request is pending", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    renderAt("/");
    expect(
      within(
        screen.getByRole("region", {
          name: translate("public.healthHeading", "zh-TW"),
        }),
      ).getByRole("status"),
    ).toHaveTextContent(translate("public.healthLoading", "zh-TW"));
  });

  it("renders completed learning and resources in the public workspace overview", () => {
    renderAt("/workspace");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: translate("workspace.page.dashboard.title", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(translate("overview.networkNote", "zh-TW")),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        translate("workspace.page.dashboard.description", "zh-TW"),
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", {
        name: translate("workspace.page.dashboard.title", "zh-TW"),
      }),
    ).toHaveAttribute("aria-current", "page");
    expect(
      screen.getByRole("navigation", {
        name: translate("navigation.workspaceLabel", "zh-TW"),
      }),
    ).toBeInTheDocument();
  });

  it("opens the workspace drawer, supports Escape, and restores keyboard focus", async () => {
    const user = userEvent.setup();
    renderAt("/workspace");
    const toggle = screen.getByRole("button", {
      name: translate("navigation.open", "zh-TW"),
    });
    await user.click(toggle);
    const brand = screen.getByRole("link", {
      name: translate("common.brandHomeLabel", "zh-TW"),
    });
    expect(brand).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveFocus();
  });

  it("closes the workspace drawer after choosing a module", async () => {
    const user = userEvent.setup();
    renderAt("/workspace");
    const toggle = screen.getByRole("button", {
      name: translate("navigation.open", "zh-TW"),
    });
    await user.click(toggle);
    await user.click(
      screen.getByRole("link", {
        name: translate("workspace.page.software.title", "zh-TW"),
      }),
    );
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("workspace.page.software.title", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps global controls in language, appearance, and account order", async () => {
    const user = userEvent.setup();
    renderAt("/workspace");
    const controls = screen.getByLabelText(
      translate("common.globalControlsLabel", "zh-TW"),
    );
    expect(
      Array.from(controls.children).map(
        (child) =>
          child.getAttribute("aria-label") ??
          child.querySelector("button")?.getAttribute("aria-label"),
      ),
    ).toEqual([
      translate("common.languageLabel", "zh-TW"),
      translate("common.appearanceLabel", "zh-TW"),
      translate("common.accountMenu", "zh-TW"),
    ]);
    expect(
      screen.getByRole("button", {
        name: translate("common.languageEnglish", "zh-TW"),
      }),
    ).toBeEnabled();
    const appearanceGroup = screen.getByRole("group", {
      name: translate("common.appearanceLabel", "zh-TW"),
    });
    const themeButtons = within(appearanceGroup).getAllByRole("button");
    expect(themeButtons).toHaveLength(1);
    themeButtons.forEach((button) => expect(button).toBeEnabled());
    const menuButton = within(controls).getByRole("button", {
      name: translate("common.accountMenu", "zh-TW"),
    });
    expect(menuButton).toHaveAttribute("aria-expanded", "false");
    await user.click(menuButton);
    expect(menuButton).toHaveAttribute("aria-expanded", "true");
    expect(
      within(controls).getByRole("link", {
        name: translate("workspace.page.settings.title", "zh-TW"),
      }),
    ).toHaveAttribute("href", "/workspace/settings");
    expect(
      within(controls).getByRole("link", {
        name: translate("common.signIn", "zh-TW"),
      }),
    ).toHaveAttribute("href", "/login");
    expect(
      within(controls).getByRole("button", {
        name: translate("common.signOut", "zh-TW"),
      }),
    ).toBeDisabled();
    await user.keyboard("{Escape}");
    expect(menuButton).toHaveAttribute("aria-expanded", "false");
    expect(menuButton).toHaveFocus();
  });

  it("links the public account button to the sign-in screen", () => {
    renderAt("/");
    expect(
      screen.getByRole("link", {
        name: translate("common.signIn", "zh-TW"),
      }),
    ).toHaveAttribute("href", "/login");
  });

  it("opens a modal public navigation, closes on Escape, and restores focus", async () => {
    const user = userEvent.setup();
    renderAt("/");
    const toggle = screen.getByRole("button", {
      name: translate("navigation.open", "zh-TW"),
    });
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const dialog = screen.getByRole("dialog", {
      name: translate("navigation.dialogTitle", "zh-TW"),
    });
    expect(
      within(dialog).getByRole("link", {
        name: translate("public.page.about.title", "zh-TW"),
      }),
    ).toHaveAttribute("href", "/about");
    const closeButton = within(dialog).getByRole("button", {
      name: translate("navigation.close", "zh-TW"),
    });
    expect(closeButton).toHaveFocus();
    expect(
      within(dialog).getByRole("link", {
        name: translate("public.workspaceLink", "zh-TW"),
      }),
    ).toHaveAttribute("href", "/workspace");
    // The sign-in entry is the last focusable item; Tab wraps to Close.
    const signInLink = within(dialog).getByRole("link", {
      name: translate("common.signIn", "zh-TW"),
    });
    signInLink.focus();
    await user.keyboard("{Tab}");
    expect(closeButton).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveFocus();
    await user.click(toggle);
    const reopenedDialog = screen.getByRole("dialog", {
      name: translate("navigation.dialogTitle", "zh-TW"),
    });
    await user.click(
      within(reopenedDialog).getByRole("link", {
        name: translate("public.page.about.title", "zh-TW"),
      }),
    );
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("public.page.about.title", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("renders an accessible 404 and a working home link", () => {
    renderAt("/not-a-page");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: translate("public.notFoundTitle", "zh-TW"),
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: translate("common.backHome", "zh-TW") }),
    ).toHaveAttribute("href", "/");
  });

  it("exposes the component gallery only in the development build", async () => {
    renderAt("/__dev/components");
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: translate("gallery.title", "zh-TW"),
      }),
    ).toBeInTheDocument();
  });
});

describe("internationalization and token foundations", () => {
  it("provides matching Traditional Chinese and English key sets", () => {
    expect(Object.keys(resources["zh-TW"]).sort()).toEqual(
      Object.keys(resources.en).sort(),
    );
    expect(translate("public.homeTitle", "zh-TW")).toBe("量子工程實驗室");
    expect(translate("public.homeTitle", "en")).toBe("Quantum Engineering Lab");
  });

  it("centralizes semantic palettes, type, spacing, layout, and motion tokens", () => {
    for (const token of [
      "--color-bg",
      "--color-surface-elevated",
      "--color-text-primary",
      "--color-text-muted",
      "--color-accent-hover",
      "--color-success",
      "--color-warning",
      "--color-error",
      "--color-info",
      "--color-focus",
      "--color-disabled",
      "--color-backdrop",
      "--font-size-display",
      "--space-16",
      "--radius-pill",
      "--shadow-dialog",
      "--motion-slow",
      "--layout-sidebar-width",
      "--z-modal",
    ]) {
      expect(tokenStyles).toContain(token);
    }
    expect(tokenStyles).toContain('[data-theme="light"]');
    expect(tokenStyles).toContain('[data-theme="dark"]');
    expect(globalStyles).toContain("max-width: 40rem");
    expect(globalStyles).toContain("prefers-reduced-motion: reduce");
  });
});
