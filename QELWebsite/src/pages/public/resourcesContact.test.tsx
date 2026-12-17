import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { routePaths } from "../../routes/routeDefinitions";
import { contactDetails } from "./contactCopy";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("v0.2E public contact", () => {
  it("implements the final brief with four audiences, exact contacts and no message body", async () => {
    renderAt(routePaths.contact);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "探索新知。 共創量子未來。",
      }),
    ).toBeVisible();
    for (const role of [
      "博士後研究員",
      "博士班學生",
      "碩士班學生",
      "大學部學生",
    ])
      expect(screen.getByText(role, { exact: true })).toBeVisible();
    expect(screen.getByText("物理館 415 室", { exact: true })).toBeVisible();
    expect(
      screen.getByText("物理館 328、330 室", { exact: true }),
    ).toBeVisible();
    expect(
      screen.getByText("621301 嘉義縣民雄鄉大學路一段 168 號"),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "05-2720587" })).toHaveAttribute(
      "href",
      "tel:+88652720587",
    );
    for (const extension of ["66327", "61340", "61341"])
      expect(
        document.querySelector(`a[href="tel:+88652720411;ext=${extension}"]`),
      ).not.toBeNull();
    for (const cta of screen.getAllByRole("link", { name: "聯絡教授" }))
      expect(cta).toHaveAttribute("href", contactDetails.mailto);
    for (const link of document.querySelectorAll<HTMLAnchorElement>(
      'main a[href^="mailto:"]',
    ))
      expect(new URL(link.href).searchParams.has("body")).toBe(false);
    expect(
      document.querySelectorAll(
        "main form,main input,main textarea,main iframe,main canvas",
      ),
    ).toHaveLength(0);
    expect(
      screen.getByRole("img", {
        name: "QEL 微波實驗裝置的原創研究插圖",
      }),
    ).toBeVisible();
    expect(
      screen.getByText(
        "走近 QEL 的微波研究；為追求可視化，相對比例與實際有大偏差。",
      ),
    ).toBeVisible();
    expect(document.querySelector(".photon-magnon-diagram")).toBeNull();
    expect(document.querySelectorAll('[data-art-part="yig"]')).toHaveLength(1);
    const maps = screen.getByRole("link", { name: /在 Google 地圖查看/ });
    expect(maps).toHaveAttribute("href", contactDetails.maps);
    expect(maps).toHaveAttribute("target", "_blank");
    expect(maps).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText(/不代表目前保證有正式開缺/)).toBeVisible();
  });
  it("localizes the complete final page and uses existing theme portraits", async () => {
    localStorage.setItem("qel-language", "en");
    localStorage.setItem("qel-theme-mode", "light");
    renderAt(routePaths.contact);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Discover. Research. Create.",
      }),
    ).toBeVisible();
    expect(document.title).toBe("Contact & Opportunities | QEL");
    for (const role of [
      "Postdoctoral Researchers",
      "Doctoral Students",
      "Master's Students",
      "Undergraduate Students",
    ])
      expect(screen.getByText(role, { exact: true })).toBeVisible();
    expect(screen.getByText("Physics Building, Rooms 328 & 330")).toBeVisible();
    expect(
      screen.getByText(
        "No. 168, Section 1, University Road, Minxiong, Chiayi County 621301, Taiwan",
      ),
    ).toBeVisible();
    expect(
      screen.getByRole("img", { name: "Dr. Example Professor" }),
    ).toHaveAttribute("src", "/people/professor-portrait-light.png");
    expect(document.documentElement).toHaveAttribute("lang", "en");
  });
  it("copies only the email address with keyboard and announces success", async () => {
    const user = userEvent.setup();
    const write = vi
      .spyOn(navigator.clipboard, "writeText")
      .mockResolvedValue();
    renderAt(routePaths.contact);
    const copy = await screen.findByRole("button", { name: "複製信箱" });
    copy.focus();
    await user.keyboard("{Enter}");
    expect(write).toHaveBeenCalledExactlyOnceWith("professor@example.edu");
    expect(await screen.findByRole("status")).toHaveTextContent("已複製信箱");
  });
  it("keeps a usable email when clipboard permission is denied", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(
      new DOMException("denied", "NotAllowedError"),
    );
    renderAt(routePaths.contact);
    await user.click(await screen.findByRole("button", { name: "複製信箱" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "請選取上方信箱後手動複製。",
    );
    for (const link of screen.getAllByRole("link", {
      name: "professor@example.edu",
    }))
      expect(link).toHaveAttribute("href", "mailto:professor@example.edu");
  });
});
