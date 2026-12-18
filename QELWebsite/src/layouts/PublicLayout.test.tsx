import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { renderAt } from "../test/render";

afterEach(() => {
  cleanup();
  localStorage.clear();
});
const triggers = () =>
  Array.from(
    document.querySelectorAll<HTMLButtonElement>(".primary-nav__trigger"),
  );
describe("public navigation disclosures", () => {
  it("keeps one group open and dismisses it on outside click", async () => {
    const user = userEvent.setup();
    renderAt("/about");
    await user.click(triggers()[0]!);
    expect(triggers()[0]).toHaveAttribute("aria-expanded", "true");
    await user.click(triggers()[1]!);
    expect(triggers()[0]).toHaveAttribute("aria-expanded", "false");
    expect(triggers()[1]).toHaveAttribute("aria-expanded", "true");
    await user.click(
      screen.getByRole("heading", { level: 1, name: "關於 QEL" }),
    );
    expect(
      triggers().every((t) => t.getAttribute("aria-expanded") === "false"),
    ).toBe(true);
  });
  it("supports arrow entry and Escape returning focus to its trigger", async () => {
    const user = userEvent.setup();
    renderAt("/about");
    const trigger = triggers()[0]!;
    trigger.focus();
    await user.keyboard("{ArrowDown}");
    const menu = document.getElementById(
      trigger.getAttribute("aria-controls")!,
    )!;
    const first = await within(menu).findByRole("link", { name: "關於 QEL" });
    // Focus moves after the menu opens (next frame); wait for it on slow CI.
    await waitFor(() => expect(first).toHaveFocus());
    await user.keyboard("{Escape}");
    expect(trigger).toHaveFocus();
    expect(trigger).toHaveAttribute("aria-expanded", "false");
  });
  it("closes when selecting the current route as well as another page", async () => {
    const user = userEvent.setup();
    renderAt("/about");
    await user.click(triggers()[0]!);
    await user.click(
      within(document.getElementById("public-menu-qel")!).getByRole("link", {
        name: "關於 QEL",
      }),
    );
    expect(triggers()[0]).toHaveAttribute("aria-expanded", "false");
    await user.click(triggers()[0]!);
    await user.click(
      within(document.getElementById("public-menu-qel")!).getByRole("link", {
        name: "成員與校友",
      }),
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "成員與校友" }),
    ).toBeVisible();
    expect(triggers()[0]).toHaveAttribute("aria-expanded", "false");
  });
  it("closes the mobile drawer even when its current-page link is selected", async () => {
    const user = userEvent.setup();
    renderAt("/about");
    await user.click(screen.getByRole("button", { name: "開啟導覽" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("link", { name: "關於 QEL" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("offers sign-in inside the mobile menu", async () => {
    const user = userEvent.setup();
    renderAt("/about");
    await user.click(screen.getByRole("button", { name: "開啟導覽" }));
    const dialog = screen.getByRole("dialog");
    const signIn = within(dialog).getByRole("link", { name: "登入" });
    expect(signIn).toHaveAttribute("href", "/login");
    await user.click(signIn);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("public site boundary", () => {
  it("links into the workspace only from the header entry, and search lists public pages only", async () => {
    const user = userEvent.setup();
    renderAt("/publications");
    await screen.findByRole("heading", { level: 1 });
    const workspaceLinks = Array.from(
      document.querySelectorAll<HTMLAnchorElement>('a[href^="/workspace"]'),
    );
    // only the header entry (desktop bar or mobile menu) and the account menu
    expect(workspaceLinks.length).toBeGreaterThan(0);
    for (const link of workspaceLinks)
      expect(
        link.closest("header, .public-mobile-dialog, .account-menu"),
        link.outerHTML,
      ).not.toBeNull();
    expect(document.querySelector('footer a[href^="/workspace"]')).toBeNull();
    expect(document.querySelector('main a[href^="/workspace"]')).toBeNull();

    const search = document.querySelector<HTMLElement>(".global-search")!;
    await user.click(search.querySelector("button")!);
    await user.type(within(search).getByRole("searchbox"), "工作");
    expect(search.querySelector('a[href^="/workspace"]')).toBeNull();
    await user.clear(within(search).getByRole("searchbox"));
    await user.type(within(search).getByRole("searchbox"), "論文");
    expect(search.querySelector('a[href="/publications"]')).not.toBeNull();
  });
});
