import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../test/render";
import { readStoredLocale } from "./config";
import { I18nProvider } from "./I18nProvider";
import { useI18n } from "./useI18n";
import {
  formatDate,
  formatNumber,
  resolveTranslation,
  translate,
  translatePlural,
} from "./translate";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function LanguageProbe() {
  const {
    locale,
    setLocale,
    t,
    tPlural,
    formatNumber: localNumber,
  } = useI18n();
  return (
    <section>
      <output aria-label="current locale">{locale}</output>
      <p>{t("gallery.selectedMode", { mode: "light", appearance: "dark" })}</p>
      <p>{tPlural("resultCount", 2)}</p>
      <p>{localNumber(12345.6)}</p>
      <button onClick={() => setLocale("en")} type="button">
        Switch language
      </button>
    </section>
  );
}

function renderProbe() {
  return render(
    <I18nProvider>
      <LanguageProbe />
    </I18nProvider>,
  );
}

function stubPendingHealthRequest() {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => undefined)),
  );
}

describe("internationalization engine", () => {
  it.each(["en", "zh-TW"] as const)(
    "honours an explicit saved %s preference on first mount",
    (locale) => {
      window.localStorage.setItem("qel-language", locale);
      renderProbe();
      expect(readStoredLocale()).toBe(locale);
      expect(screen.getByLabelText("current locale")).toHaveTextContent(locale);
      expect(document.documentElement.lang).toBe(locale);
    },
  );

  it.each([null, "invalid", "en", "zh-TW"])(
    "keeps pre-React HTML language consistent for saved preference %s",
    (saved) => {
      const html = readFileSync("index.html", "utf8");
      const bootstrap = html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
      const document = {
        documentElement: { lang: "en", dataset: {}, style: {} },
      };
      runInNewContext(bootstrap!, {
        document,
        localStorage: {
          getItem: (key: string) => (key === "qel-language" ? saved : null),
        },
        window: { matchMedia: () => ({ matches: false }) },
      });
      expect(document.documentElement.lang).toBe(
        saved === "zh-TW" ? "zh-TW" : "en",
      );
      expect(html).toContain('<html lang="en">');
    },
  );

  it("uses English as the default locale", () => {
    window.localStorage.clear();
    expect(readStoredLocale()).toBe("en");
    renderProbe();
    expect(screen.getByLabelText("current locale")).toHaveTextContent("en");
  });

  it("switches the entire current route to English without reloading", async () => {
    window.localStorage.setItem("qel-language", "zh-TW");
    stubPendingHealthRequest();
    const user = userEvent.setup();
    renderAt("/");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Explore quantum systems.",
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("navigation", { name: "Primary navigation" }),
    ).toBeVisible();
    expect(document.documentElement.lang).toBe("en");
  });

  it("switches back to Traditional Chinese", async () => {
    stubPendingHealthRequest();
    window.localStorage.setItem("qel-language", "en");
    const user = userEvent.setup();
    renderAt("/");
    await user.click(screen.getByRole("button", { name: "繁體中文" }));
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "從微波，探索量子。",
      }),
    ).toBeVisible();
    expect(document.documentElement.lang).toBe("zh-TW");
  });

  it("persists the chosen language across a fresh render", async () => {
    stubPendingHealthRequest();
    const user = userEvent.setup();
    const first = renderAt("/");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(window.localStorage.getItem("qel-language")).toBe("en");
    first.unmount();
    renderAt("/");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Explore quantum systems.",
      }),
    ).toBeVisible();
  });

  it("falls back to English when saved language is invalid", () => {
    window.localStorage.setItem("qel-language", "ja");
    expect(readStoredLocale()).toBe("en");
    renderProbe();
    expect(screen.getByLabelText("current locale")).toHaveTextContent("en");
  });

  it("uses the default language if local storage cannot be read", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("Storage blocked");
    });
    expect(readStoredLocale()).toBe("en");
    renderProbe();
    expect(screen.getByLabelText("current locale")).toHaveTextContent("en");
  });

  it("keeps the current session switch when local storage cannot be written", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("Storage blocked");
    });
    const user = userEvent.setup();
    renderProbe();
    await user.click(screen.getByRole("button", { name: "Switch language" }));
    expect(screen.getByLabelText("current locale")).toHaveTextContent("en");
    expect(screen.getByText("Selected: light · Showing dark")).toBeVisible();
  });

  it("uses the English text as a safe fallback when a localized message is absent", () => {
    const result = resolveTranslation("public.example", "zh-TW", {
      "zh-TW": { public: {} },
      en: { public: { example: "Example text" } },
    });
    expect(result).toMatchObject({
      value: "Example text",
      locale: "en",
      usedFallback: true,
      missing: false,
    });
  });

  it("detects a key that is missing from every translation resource", () => {
    expect(resolveTranslation("public.missing", "en")).toMatchObject({
      value: "public.missing",
      missing: true,
    });
  });

  it("interpolates named values and leaves unknown placeholders visible", () => {
    expect(
      translate("gallery.selectedMode", "en", {
        mode: "Dark",
        appearance: "dark",
      }),
    ).toBe("Selected: Dark · Showing dark");
    expect(translate("gallery.selectedMode", "en")).toContain("{mode}");
  });

  it("pluralizes result counts using the active locale", () => {
    expect(translatePlural("resultCount", 1, "en")).toBe("1 result");
    expect(translatePlural("resultCount", 2, "en")).toBe("2 results");
    expect(translatePlural("resultCount", 2, "zh-TW")).toBe("2 個結果");
  });

  it("formats numbers and dates with Intl using the selected locale", () => {
    const date = new Date("2026-10-12T12:00:00.000Z");
    expect(formatNumber(12345.6, "en")).toBe("12,345.6");
    expect(formatNumber(12345.6, "zh-TW")).toContain("12,345.6");
    expect(
      formatDate(date, "en", { dateStyle: "medium", timeZone: "UTC" }),
    ).toBe(
      new Intl.DateTimeFormat("en", {
        dateStyle: "medium",
        timeZone: "UTC",
      }).format(date),
    );
    expect(
      formatDate(date, "zh-TW", { dateStyle: "medium", timeZone: "UTC" }),
    ).toBe(
      new Intl.DateTimeFormat("zh-TW", {
        dateStyle: "medium",
        timeZone: "UTC",
      }).format(date),
    );
  });

  it("supports keyboard interaction with the language buttons", async () => {
    stubPendingHealthRequest();
    const user = userEvent.setup();
    renderAt("/");
    const chinese = screen.getByRole("button", { name: "繁體中文" });
    const english = screen.getByRole("button", { name: "English" });
    chinese.focus();
    expect(chinese).toHaveFocus();
    await user.tab();
    expect(english).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(document.documentElement.lang).toBe("en");
    await user.tab();
    const appearance = within(
      screen.getByRole("group", { name: "Appearance" }),
    ).getByRole("button");
    expect(appearance).toHaveFocus();
    expect(english).toHaveAttribute("aria-pressed", "true");
  });

  it("keeps language and theme preferences independent", async () => {
    window.localStorage.setItem("qel-language", "zh-TW");
    stubPendingHealthRequest();
    const user = userEvent.setup();
    renderAt("/");
    const appearance = within(
      screen.getByRole("group", { name: "外觀" }),
    ).getByRole("button");
    await user.click(appearance);
    await user.click(appearance);
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem("qel-theme-mode")).toBe("light");
    expect(window.localStorage.getItem("qel-language")).toBe("en");
    expect(appearance).toHaveAttribute("data-theme-mode", "light");
  });

  it("updates document language, title, and description with the selection", async () => {
    stubPendingHealthRequest();
    const user = userEvent.setup();
    renderAt("/");
    await user.click(screen.getByRole("button", { name: "English" }));
    await waitFor(() => expect(document.documentElement.lang).toBe("en"));
    expect(document.title).toBe("Home | QEL");
    expect(document.querySelector('meta[name="description"]')).toHaveAttribute(
      "content",
      "An introduction to the Quantum Engineering Lab and its approved public information.",
    );
  });

  it("updates route labels and page content after language changes", async () => {
    stubPendingHealthRequest();
    const user = userEvent.setup();
    renderAt("/");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(
      within(
        screen.getByRole("navigation", { name: "Primary navigation" }),
      ).getByRole("link", { name: "Lab Workspace" }),
    ).toHaveAttribute("href", "/workspace");
  });
});
