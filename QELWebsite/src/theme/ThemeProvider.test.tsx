import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../test/render";
import { ThemeProvider } from "./ThemeProvider";
import { useTheme } from "./useTheme";
import { resolveAppearance } from "./theme";

const changeListeners = new Set<(event: MediaQueryListEvent) => void>();
let operatingSystemDark = false;

function installMatchMedia(initialDark: boolean) {
  operatingSystemDark = initialDark;
  changeListeners.clear();
  const query = {
    get matches() {
      return operatingSystemDark;
    },
    media: "(prefers-color-scheme: dark)",
    onchange: null,
    addEventListener: (
      _type: string,
      listener: EventListenerOrEventListenerObject,
    ) => {
      if (typeof listener === "function")
        changeListeners.add(listener as (event: MediaQueryListEvent) => void);
    },
    removeEventListener: (
      _type: string,
      listener: EventListenerOrEventListenerObject,
    ) => {
      if (typeof listener === "function")
        changeListeners.delete(
          listener as (event: MediaQueryListEvent) => void,
        );
    },
  } as unknown as MediaQueryList;
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => query),
  );
}

function setOperatingSystemTheme(dark: boolean) {
  operatingSystemDark = dark;
  const event = Object.assign(new Event("change"), {
    matches: dark,
    media: "(prefers-color-scheme: dark)",
  }) as MediaQueryListEvent;
  act(() => changeListeners.forEach((listener) => listener(event)));
}

function ThemeProbe() {
  const { mode, resolvedAppearance, setMode } = useTheme();
  return (
    <div>
      <p role="status">
        {mode} / {resolvedAppearance}
      </p>
      <button onClick={() => setMode("light")} type="button">
        Force light
      </button>
      <button onClick={() => setMode("dark")} type="button">
        Force dark
      </button>
      <button onClick={() => setMode("system")} type="button">
        Follow system
      </button>
    </div>
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
beforeEach(() => {
  window.localStorage.clear();
  installMatchMedia(false);
});

describe("three-mode theme engine", () => {
  it("resolves light, dark, and system preferences", () => {
    expect(resolveAppearance("light", true)).toBe("light");
    expect(resolveAppearance("dark", false)).toBe("dark");
    expect(resolveAppearance("system", false)).toBe("light");
    expect(resolveAppearance("system", true)).toBe("dark");
  });

  it("opens in dark mode by default, even on a light operating system", async () => {
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("dark / dark");
    await waitFor(() =>
      expect(document.documentElement).toHaveAttribute("data-theme", "dark"),
    );
  });

  it("opens in dark mode by default on a dark operating system", async () => {
    installMatchMedia(true);
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("dark / dark");
    await waitFor(() =>
      expect(document.documentElement).toHaveAttribute("data-theme", "dark"),
    );
  });

  it("updates appearance when the operating system changes in System mode", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Follow system" }));
    setOperatingSystemTheme(true);
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("system / dark"),
    );
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  });

  it.each(["light", "dark"] as const)(
    "ignores operating-system changes when %s is forced",
    async (mode) => {
      const user = userEvent.setup();
      render(
        <ThemeProvider>
          <ThemeProbe />
        </ThemeProvider>,
      );
      await user.click(
        screen.getByRole("button", {
          name: mode === "light" ? "Force light" : "Force dark",
        }),
      );
      const expected = mode === "light" ? "light" : "dark";
      setOperatingSystemTheme(mode !== "light");
      await waitFor(() =>
        expect(screen.getByRole("status")).toHaveTextContent(
          `${mode} / ${expected}`,
        ),
      );
      expect(document.documentElement).toHaveAttribute("data-theme", expected);
    },
  );

  it("persists a mode between provider mounts", async () => {
    const user = userEvent.setup();
    const view = render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Force dark" }));
    expect(window.localStorage.getItem("qel-theme-mode")).toBe("dark");
    view.unmount();
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("dark / dark");
  });

  it("falls back to dark mode when a stored preference is invalid", () => {
    window.localStorage.setItem("qel-theme-mode", "ultraviolet");
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("dark / dark");
  });

  it("remains usable when reading and writing local storage is blocked", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("Blocked", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("Blocked", "SecurityError");
    });
    const user = userEvent.setup();
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("dark / dark");
    await user.click(screen.getByRole("button", { name: "Force light" }));
    expect(screen.getByRole("status")).toHaveTextContent("light / light");
  });

  it("switches appearance through the shared header control", async () => {
    const user = userEvent.setup();
    renderAt("/workspace");
    const group = screen.getByRole("group", { name: "外觀" });
    expect(within(group).getAllByRole("button")).toHaveLength(1);
    const appearance = within(group).getByRole("button");
    expect(appearance).toHaveAttribute("data-theme-mode", "dark");
    await user.click(appearance);
    expect(appearance).toHaveAttribute("data-theme-mode", "system");
    await user.click(appearance);
    expect(appearance).toHaveAttribute("data-theme-mode", "light");
    await waitFor(() =>
      expect(document.documentElement).toHaveAttribute("data-theme", "light"),
    );
    expect(window.localStorage.getItem("qel-theme-mode")).toBe("light");
  });

  it("keeps language switching available and preserves it when theme changes", async () => {
    const user = userEvent.setup();
    renderAt("/");

    await user.click(screen.getByRole("button", { name: "English" }));
    const appearance = within(
      screen.getByRole("group", { name: "Appearance" }),
    ).getByRole("button");
    await user.click(appearance);
    await user.click(appearance);

    expect(document.documentElement).toHaveAttribute("lang", "en");
    expect(window.localStorage.getItem("qel-language")).toBe("en");
    expect(window.localStorage.getItem("qel-theme-mode")).toBe("light");
    expect(appearance).toHaveAttribute("data-theme-mode", "light");
  });

  it("initializes the document theme before the application module runs", () => {
    const html = readFileSync("index.html", "utf8");
    expect(html.indexOf("qel-theme-mode")).toBeLessThan(
      html.indexOf("/src/main.tsx"),
    );
    expect(html).toContain("document.documentElement.dataset.theme");
    // first visit: dark theme and English before any preference is saved
    expect(html).toContain('let mode = "dark";');
    expect(html).toContain('let locale = "en";');
  });
});
