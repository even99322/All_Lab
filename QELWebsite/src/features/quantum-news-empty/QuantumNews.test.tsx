import { StrictMode } from "react";
import { renderToString } from "react-dom/server";
import {
  act,
  cleanup,
  fireEvent,
  renderHook,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { IDBFactory } from "fake-indexeddb";
import { renderAt } from "../../test/render";
import { NewsPage } from "../../pages/public/NewsPage";
import { chooseEffect, EFFECT_COUNT, useQuantumSelection } from "./selection";
import { QuantumNewsEmptyState } from "./QuantumNewsEmptyState";
import { effectRegistry } from "./registry";
import { words, effectCopy } from "./copy";
import { announcementRepository } from "../announcements/repository";
import {
  emptySnapshot,
  newAnnouncement,
  type Announcement,
} from "../announcements/model";
import { eligiblePublicNews } from "../announcements/useAnnouncements";
import { announcementArticle } from "../announcements/model";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("qel-language", "en");
  vi.stubGlobal("indexedDB", new IDBFactory());
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
});
const row = (id = "Test news"): Announcement => ({
  ...newAnnouncement(),
  id: id.toLowerCase().replace(/\s/g, "-"),
  title: { en: id, "zh-TW": id },
  body: { en: "Actual entered text", "zh-TW": "實際輸入內容" },
  audience: "public",
  status: "published",
});
function Switches() {
  const { setLocale } = useI18n(),
    { setMode } = useTheme();
  return (
    <>
      <button onClick={() => setLocale("zh-TW")}>Chinese</button>
      <button onClick={() => setLocale("en")}>English</button>
      <button onClick={() => setMode("dark")}>Dark mode test</button>
      <button onClick={() => setMode("light")}>Light mode test</button>
    </>
  );
}
function page() {
  return renderAt(
    "/news",
    <>
      <Switches />
      <NewsPage />
    </>,
  );
}
function illustration(index: number) {
  return renderAt(
    "/news",
    <>
      <Switches />
      <QuantumNewsEmptyState index={index} />
    </>,
  );
}
const emptyText = words.empty[0];

describe("visit-scoped uniform choice", () => {
  it.each(Array.from({ length: 10 }, (_, i) => i))(
    "selects bin %i including both boundaries",
    (i) => {
      expect(chooseEffect(() => (i + 0.001) / 10)).toBe(i);
      expect(chooseEffect(() => (i + 0.999) / 10)).toBe(i);
    },
  );
  it("has exactly ten equal bins; repeats are permitted", () => {
    const counts = Array(10).fill(0);
    for (let i = 0; i < 10000; i++)
      counts[chooseEffect(() => (i + 0.5) / 10000)]++;
    expect(counts).toEqual(Array(10).fill(1000));
    expect(chooseEffect(() => 0)).toBe(0);
    expect(chooseEffect(() => 0.999999)).toBe(9);
    expect(chooseEffect(() => 0.23)).toBe(chooseEffect(() => 0.23));
    expect(effectRegistry).toHaveLength(EFFECT_COUNT);
  });
  it.each([-1, 1, NaN, Infinity])("rejects invalid random %s", (value) =>
    expect(() => chooseEffect(() => value)).toThrow(RangeError),
  );
  it("draws only once after Empty, including StrictMode effect replay and eligibility changes", () => {
    const choose = vi.fn(() => 3);
    const wrapper = ({ children }: { children: React.ReactNode }) => (
      <StrictMode>{children}</StrictMode>
    );
    const h = renderHook(
      ({ eligible }) => useQuantumSelection(eligible, choose),
      { initialProps: { eligible: false }, wrapper },
    );
    expect(choose).not.toHaveBeenCalled();
    h.rerender({ eligible: true });
    expect(h.result.current).toBe(3);
    h.rerender({ eligible: false });
    h.rerender({ eligible: true });
    expect(choose).toHaveBeenCalledTimes(1);
    h.unmount();
    const again = renderHook(() => useQuantumSelection(true, choose), {
      wrapper,
    });
    expect(again.result.current).toBe(3);
    expect(choose).toHaveBeenCalledTimes(2);
  });
  it("draws again only for a real Back/Forward cache restoration and cleans up", () => {
    const choose = vi.fn(() => 5);
    const { unmount } = renderHook(() => useQuantumSelection(true, choose));
    act(() =>
      window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: false }),
      ),
    );
    expect(choose).toHaveBeenCalledTimes(1);
    act(() =>
      window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
      ),
    );
    expect(choose).toHaveBeenCalledTimes(2);
    unmount();
    act(() =>
      window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
      ),
    );
    expect(choose).toHaveBeenCalledTimes(2);
  });
  it("never draws on the server", () => {
    const choose = vi.fn(() => 4);
    function Server() {
      return <p>{useQuantumSelection(true, choose) ?? "pending"}</p>;
    }
    expect(renderToString(<Server />)).toContain("pending");
    expect(choose).not.toHaveBeenCalled();
  });
});

describe("feed lifecycle and privacy", () => {
  it("does not confuse pending read with Empty", async () => {
    let resolve!: (s: ReturnType<typeof emptySnapshot>) => void;
    vi.spyOn(announcementRepository, "read").mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    page();
    expect(screen.getByText(words.loading[0])).toBeVisible();
    expect(document.querySelector("[data-effect]")).toBeNull();
    await act(async () => resolve(emptySnapshot()));
    await screen.findByText(emptyText);
    expect(document.querySelectorAll("[data-effect]")).toHaveLength(1);
  });
  it("shows Error, never a joke; retry can resolve to confirmed Empty", async () => {
    vi.spyOn(announcementRepository, "read")
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValue(emptySnapshot());
    page();
    expect(await screen.findByRole("alert")).toHaveTextContent(words.error[0]);
    expect(document.querySelector("[data-effect]")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: words.retry[0] }));
    await screen.findByText(emptyText);
  });
  it("reports unavailable storage as Error", async () => {
    vi.stubGlobal("indexedDB", undefined);
    page();
    await screen.findByRole("alert");
    expect(screen.queryByText(emptyText)).not.toBeInTheDocument();
  });
  it("keeps future display dates immediate and excludes draft/internal", async () => {
    let s = await announcementRepository.save(
      { ...row("Future approved"), date: "2099-12-31" },
      0,
    );
    s = await announcementRepository.save(
      { ...row("Private secret"), audience: "internal" },
      s.revision,
    );
    await announcementRepository.save(
      { ...row("Draft secret"), status: "draft" },
      s.revision,
    );
    const read = vi.spyOn(announcementRepository, "read");
    page();
    await screen.findByRole("heading", { name: "Future approved" });
    expect(screen.queryByText(emptyText)).not.toBeInTheDocument();
    expect(screen.queryByText("Private secret")).not.toBeInTheDocument();
    expect(screen.queryByText("Draft secret")).not.toBeInTheDocument();
    expect(read.mock.calls.every(([scope]) => scope === "public")).toBe(true);
  });
  it("retains approved state, visibility and valid date checks", () => {
    const valid = announcementArticle(row());
    const list = eligiblePublicNews([
      valid,
      { ...valid, id: "hidden", visible: false },
      { ...valid, id: "draft", state: "draft" },
      { ...valid, id: "date", publishedAt: "invalid" },
    ]);
    expect(list).toEqual([valid]);
  });
  it("uses ordinary No Results for an empty search; clearing it retains the selected effect", async () => {
    page();
    await screen.findByText(emptyText);
    const initial = document
      .querySelector("[data-effect]")
      ?.getAttribute("data-effect");
    const search = screen.getByRole("searchbox");
    await userEvent.type(search, "no match");
    expect(screen.queryByText(emptyText)).not.toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "No matching updates" }),
    ).toBeInTheDocument();
    await userEvent.clear(search);
    await screen.findByText(emptyText);
    expect(document.querySelector("[data-effect]")).toHaveAttribute(
      "data-effect",
      initial,
    );
  });
  it("does not show a quantum state for filtered populated data", async () => {
    await announcementRepository.save(row(), 0);
    page();
    await screen.findByRole("heading", { name: "Test news" });
    await userEvent.type(screen.getByRole("searchbox"), "missing");
    expect(screen.queryByText(emptyText)).not.toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "No matching updates" }),
    ).toBeInTheDocument();
  });
  it("updates Empty to Populated immediately and retains same visit choice on withdrawal", async () => {
    page();
    await screen.findByText(emptyText);
    const initial = document
      .querySelector("[data-effect]")
      ?.getAttribute("data-effect");
    await act(async () => {
      await announcementRepository.save(row(), 0);
    });
    await screen.findByRole("heading", { name: "Test news" });
    expect(document.querySelector("[data-effect]")).toBeNull();
    await act(async () => {
      await announcementRepository.save({ ...row(), audience: "internal" }, 1);
    });
    await screen.findByText(emptyText);
    expect(document.querySelector("[data-effect]")).toHaveAttribute(
      "data-effect",
      initial,
    );
  });
  it("keeps selection across locale/theme/resize/time and does not persist it", async () => {
    const get = vi.spyOn(Storage.prototype, "getItem"),
      set = vi.spyOn(Storage.prototype, "setItem");
    page();
    await screen.findByText(emptyText);
    const index = document
      .querySelector("[data-effect]")
      ?.getAttribute("data-effect");
    await userEvent.click(screen.getByText("Chinese"));
    await screen.findByText(words.empty[1]);
    await userEvent.click(screen.getByText("Dark mode test"));
    await userEvent.click(screen.getByText("Light mode test"));
    act(() => {
      window.dispatchEvent(new Event("resize"));
      window.dispatchEvent(new Event("focus"));
    });
    await waitFor(() =>
      expect(document.querySelector("[data-effect]")).toHaveAttribute(
        "data-effect",
        index,
      ),
    );
    expect(
      [...get.mock.calls, ...set.mock.calls].some(([key]) =>
        /quantum|effect|joke/i.test(key),
      ),
    ).toBe(false);
    expect(document.querySelectorAll("[data-effect]")).toHaveLength(1);
  });
});

describe("all ten independent illustrations", () => {
  it.each(Array.from({ length: 10 }, (_, i) => i))(
    "renders effect %i only, bilingual, with explicit state and no selector",
    async (index) => {
      illustration(index);
      expect(screen.getAllByRole("img")).toHaveLength(1);
      expect(
        screen.getByRole("heading", { name: effectCopy(index, true).title }),
      ).toBeVisible();
      expect(screen.getByText(emptyText)).toBeVisible();
      expect(
        screen.queryByRole("button", {
          name: /previous|next|shuffle|randomize|view all/i,
        }),
      ).toBeNull();
      await userEvent.click(screen.getByText("Chinese"));
      expect(screen.getByText(words.empty[1])).toBeVisible();
      expect(screen.getByText(effectCopy(index, false).joke)).toBeVisible();
      expect(document.querySelector("[data-effect]")).toHaveAttribute(
        "data-effect",
        String(index),
      );
    },
  );
  it("opens and closes an observation box by keyboard without creating news", async () => {
    illustration(0);
    const button = screen.getByRole("button", { name: words.observe[0] });
    button.focus();
    await userEvent.keyboard("{Enter}");
    expect(
      screen.getByRole("button", { name: words.close[0] }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("0 Announcements")).not.toHaveClass("qe-hidden");
    await userEvent.keyboard(" ");
    expect(screen.getByText("0 Announcements")).toHaveClass("qe-hidden");
    expect(screen.getByText(emptyText)).toBeVisible();
  });
  it.each([2, 3, 7, 8])(
    "effect %i has an operable native slider and no selection changes",
    (index) => {
      illustration(index);
      const slider = screen.getByRole("slider");
      const old = slider.getAttribute("value");
      fireEvent.change(slider, {
        target: {
          value:
            index === 2
              ? "0.7"
              : index === 3
                ? "2"
                : index === 7
                  ? "1.5"
                  : "1.5",
        },
      });
      expect(slider.getAttribute("value")).not.toBe(old);
      expect(document.querySelector("[data-effect]")).toHaveAttribute(
        "data-effect",
        String(index),
      );
      expect(screen.getByText(emptyText)).toBeVisible();
    },
  );
  it("keeps reciprocal uncertainty widths", () => {
    illustration(8);
    fireEvent.change(screen.getByRole("slider"), { target: { value: "1.6" } });
    expect(screen.getByText("σ₁ = 1.60")).toBeVisible();
    expect(screen.getByText("σ₂ = 0.63")).toBeVisible();
    expect(screen.getByText(words.uncertaintyNote[0])).toBeVisible();
  });
  it("changes only illustrative coupling style", () => {
    illustration(2);
    fireEvent.change(screen.getByRole("slider"), { target: { value: "0.8" } });
    expect(document.querySelector("[data-coupling]")).toHaveStyle({
      strokeWidth: "5.800000000000001",
      opacity: "0.8240000000000001",
    });
  });
  it("shows reflected signal in stopband, then a passband illustration", () => {
    illustration(7);
    expect(screen.getByText(words.stop[0])).toBeVisible();
    fireEvent.change(screen.getByRole("slider"), { target: { value: "1.5" } });
    expect(screen.getByText(words.pass[0])).toBeVisible();
    expect(screen.getByText(words.bandNote[0])).toBeVisible();
  });
  it.each([4, 5, 9])(
    "one-shot effect %i completes and replays without timers",
    async (index) => {
      illustration(index);
      const button = screen.getByRole("button", {
        name: words[
          index === 4 ? "scan" : index === 5 ? "replay" : "excite"
        ][0],
      });
      await userEvent.click(button);
      const active = document.querySelector(
        index === 4
          ? ".qe-scanning"
          : index === 5
            ? ".qe-cpa-arrival"
            : ".qe-excitation",
      )!;
      expect(active).not.toBeNull();
      fireEvent.animationEnd(active);
      if (index === 4)
        expect(screen.getByRole("status")).toHaveTextContent("SCAN COMPLETE");
      if (index === 9)
        expect(screen.getByRole("status")).toHaveTextContent(
          "E₀ · Ground state",
        );
      expect(button).not.toBeDisabled();
      await userEvent.click(button);
      expect(document.querySelector("[data-effect]")).toHaveAttribute(
        "data-effect",
        String(index),
      );
    },
  );
  it.each([4, 5, 9])(
    "reduced motion makes effect %i immediately usable without animation",
    async (index) => {
      vi.stubGlobal(
        "matchMedia",
        vi.fn(() => ({
          matches: true,
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
        })),
      );
      illustration(index);
      await userEvent.click(
        screen.getByRole("button", {
          name: words[
            index === 4 ? "scan" : index === 5 ? "replay" : "excite"
          ][0],
        }),
      );
      expect(
        document.querySelector(".qe-scanning,.qe-excitation,.qe-cpa-arrival"),
      ).toBeNull();
      if (index === 4)
        expect(screen.getByRole("status")).toHaveTextContent("SCAN COMPLETE");
    },
  );
  it.each([1, 6])(
    "can pause persistent illustrative motion in effect %i",
    async (index) => {
      illustration(index);
      await userEvent.click(
        screen.getByRole("button", { name: words.pause[0] }),
      );
      expect(document.querySelector("[data-effect]")).toHaveAttribute(
        "data-paused",
        "true",
      );
      await userEvent.click(
        screen.getByRole("button", { name: words.play[0] }),
      );
      expect(document.querySelector("[data-effect]")).toHaveAttribute(
        "data-paused",
        "false",
      );
    },
  );
});
