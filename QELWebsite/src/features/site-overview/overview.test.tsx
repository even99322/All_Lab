import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { HomePage } from "../../pages/public/HomePage";
import { AboutPage } from "../../pages/public/AboutPage";
import { DashboardPage } from "./DashboardPage";
import {
  existingGuides,
  overviewCounts,
  overviewEntries,
  trainerEntrances,
  professorProfile,
} from "./catalog";
import { instruments } from "../instrument-studio/content";
import { softwareResources } from "../software-center/catalog";
import { displayableVideos } from "../video-library/filtering";
import { videoCatalog } from "../video-library/catalog";
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
describe("existing-content integration", () => {
  it("derives counts and public PDF links from the existing catalogs", () => {
    expect(overviewCounts.software).toBe(softwareResources.length);
    expect(overviewCounts.videos).toBe(displayableVideos(videoCatalog).length);
    expect(existingGuides).toHaveLength(4);
    expect(new Set(existingGuides.map((g) => g.href)).size).toBe(4);
    expect(
      existingGuides.every(
        (g) =>
          g.href.startsWith("/software-guides/") &&
          g.guide.audience === "public" &&
          g.guide.verification === "provided",
      ),
    ).toBe(true);
    expect(trainerEntrances.map((e) => e.id).sort()).toEqual(
      Object.keys(instruments).sort(),
    );
    expect(overviewEntries.every((e) => e.path.startsWith("/workspace/"))).toBe(
      true,
    );
  });
  it("shows the four completed workspace entrances and supplied guides instead of a placeholder", () => {
    renderAt("/workspace", <DashboardPage />);
    const ready = screen.getByRole("region", { name: "從一個入口開始。" });
    expect(within(ready).getAllByRole("link")).toHaveLength(4);
    expect(
      screen
        .getAllByRole("link")
        .filter((link) =>
          link.getAttribute("href")?.startsWith("/software-guides/"),
        ),
    ).toHaveLength(4);
    expect(screen.queryByText("內容將於核實後加入")).toBeNull();
    expect(screen.getByRole("link", { name: "ZNA" })).toHaveAttribute(
      "href",
      "/workspace/equipment?instrument=vna",
    );
  });
  it("uses the verified professor and live teaching links on the homepage", () => {
    localStorage.setItem("qel-theme-mode", "dark");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    renderAt("/", <HomePage />);
    // the professor block now lives on About; home keeps the research directions
    expect(
      screen.queryByRole("heading", { name: professorProfile.name["zh-TW"] }),
    ).toBeNull();
    // home lists the lab's research areas (not the professor's interests)
    expect(screen.getByText("腔體磁振子學")).toBeInTheDocument();
    expect(screen.queryByText("超導量子位元")).toBeNull();
    expect(screen.getByRole("link", { name: /認識 QEL/ })).toHaveAttribute(
      "href",
      "/about",
    );
    expect(screen.getByRole("img", { name: /3D 示意預覽/ })).toHaveAttribute(
      "src",
      "/setup-previews/overview.jpg",
    );
    expect(screen.queryByText("目前沒有經確認的紀錄")).toBeNull();
    expect(
      screen.getByRole("link", { name: professorProfile.contact!.email }),
    ).toHaveAttribute("href", "mailto:" + professorProfile.contact!.email);
  });
  it("shows existing contact and team information in About QEL without new laboratory claims", () => {
    localStorage.setItem("qel-theme-mode", "dark");
    renderAt("/about", <AboutPage />);
    expect(
      screen.getByRole("heading", { name: "研究團隊" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(professorProfile.contact!.office["zh-TW"]),
    ).toBeInTheDocument();
    expect(
      screen.getByText(professorProfile.contact!.laboratory["zh-TW"]),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("經核准後，將介紹計畫主持人、現任成員與校友。"),
    ).toBeNull();
    // About no longer repeats the home apparatus preview
    expect(screen.queryByRole("img", { name: /非實驗室實拍照片/ })).toBeNull();
  });
  it("uses English and the existing light theme on the integrated overview", () => {
    localStorage.setItem("qel-language", "en");
    localStorage.setItem("qel-theme-mode", "light");
    renderAt("/workspace", <DashboardPage />);
    expect(
      screen.getByRole("heading", { name: "Dashboard", level: 1 }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Software & Code" }),
    ).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe("light");
  });
  it("uses the apparatus render of the current theme on the homepage and links to the tour", () => {
    localStorage.setItem("qel-theme-mode", "light");
    vi.stubEnv("DEV", false);
    renderAt("/", <HomePage />);
    expect(screen.getByRole("img", { name: /3D 示意預覽/ })).toHaveAttribute(
      "src",
      "/setup-previews/light/overview.jpg",
    );
    // the closing tour starts from About QEL
    expect(screen.getByRole("link", { name: /開始導覽/ })).toHaveAttribute(
      "href",
      "/about",
    );
    expect(screen.getByText("實驗室。")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "裝置細節" })).toBeNull();
  });
  it("does not fetch backend diagnostics in the published visitor homepage", () => {
    vi.stubEnv("DEV", false);
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    renderAt("/", <HomePage />);
    expect(fetch).not.toHaveBeenCalled();
    expect(document.querySelector(".health-inline")).toBeNull();
  });
});
