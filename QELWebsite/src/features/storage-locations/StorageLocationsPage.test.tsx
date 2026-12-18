import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { StorageLocationsPage } from "./StorageLocationsPage";
import {
  GB,
  STOP_RATIO,
  STORAGE_KEY,
  defaultLocations,
  loadLocations,
  move,
  newLocation,
  plannedFor,
  routeFor,
  warnings,
} from "./storageLocations";
import type { DriveConnector } from "./driveConnector";

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("storage routing rules", () => {
  it("starts with one 15 GB drive that takes every kind", () => {
    const [a] = defaultLocations();
    expect(a!.quotaGB).toBe(15);
    expect(plannedFor("thesis", [a!])?.id).toBe(a!.id);
    expect(warnings([a!])).toEqual([
      { type: "backup-with-originals", locationId: a!.id },
    ]);
  });
  it("never treats unknown capacity as empty", () => {
    const locations = defaultLocations();
    expect(routeFor("thesis", locations, {}).status).toBe("unknown-usage");
  });
  it("uses the next drive once the first reaches the stop line", () => {
    const a = defaultLocations()[0]!;
    const b = newLocation([a], {
      name: "B",
      provider: "google-drive",
      quotaGB: 15,
      kinds: ["thesis", "backup"],
    });
    const quota = 15 * GB;
    const usage = {
      [a.id]: { usedBytes: quota * STOP_RATIO - 10, quotaBytes: quota },
      [b.id]: { usedBytes: 0, quotaBytes: quota },
    };
    expect(routeFor("thesis", [a, b], usage, 5)).toMatchObject({
      status: "ok",
      location: { id: a.id },
    });
    expect(routeFor("thesis", [a, b], usage, 50)).toMatchObject({
      status: "ok",
      location: { id: b.id },
    });
    expect(routeFor("journal", [a, b], usage, 50).status).toBe("full");
    expect(move([a, b], b.id, -1).map((l) => l.id)).toEqual([b.id, a.id]);
  });
  it("flags kinds with no drive and ignores paused drives", () => {
    const a = { ...defaultLocations()[0]!, active: false };
    expect(warnings([a]).filter((w) => w.type === "uncovered")).toHaveLength(5);
    expect(routeFor("avatar", [a], {}).status).toBe("no-location");
  });
  it("falls back to the default when stored data is broken", () => {
    localStorage.setItem(STORAGE_KEY, '[{"id":1}]');
    expect(loadLocations()).toEqual(defaultLocations());
  });
});

describe("storage locations page", () => {
  it("adds a second drive and moves backups to it", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/administration/storage", <StorageLocationsPage />);
    expect(
      screen.getByText(/尚未連線。以工作人員登入後就會使用實驗室 NAS/),
    ).toBeVisible();
    expect(screen.getByText(/備份和正本都在/)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "+ 新增雲端硬碟" }));
    const form = screen.getByRole("form", { name: "新增雲端硬碟" });
    const add = within(form).getByRole("button", { name: "新增" });
    expect(add).toBeDisabled();
    await user.type(
      within(form).getByRole("textbox", { name: "名稱" }),
      "Google 雲端硬碟 B",
    );
    await user.click(
      within(form).getByRole("checkbox", { name: "資料庫備份" }),
    );
    await user.click(add);

    const driveA = screen.getByRole("article", { name: "Google 雲端硬碟 A" });
    await user.click(
      within(driveA).getByRole("checkbox", { name: "資料庫備份" }),
    );
    expect(screen.queryByText(/備份和正本都在/)).toBeNull();
    const backupRoute = screen
      .getByText("資料庫備份", { selector: ".storage-routes span" })
      .closest("li")!;
    expect(backupRoute).toHaveTextContent("Google 雲端硬碟 B");

    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY)!);
    expect(stored).toHaveLength(2);
    expect(stored[0].kinds).not.toContain("backup");
    expect(stored[1].kinds).toEqual(["backup"]);
  });
  it("warns when a kind has nowhere to go and keeps the last drive", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/administration/storage", <StorageLocationsPage />);
    const drive = screen.getByRole("article", { name: "Google 雲端硬碟 A" });
    expect(within(drive).getByRole("button", { name: "移除" })).toBeDisabled();
    await user.click(within(drive).getByRole("checkbox", { name: "論文 PDF" }));
    expect(screen.getByText(/「論文 PDF」沒有地方存/)).toBeVisible();
    await user.click(within(drive).getByRole("button", { name: "暫停使用" }));
    expect(within(drive).getByText(/已暫停/)).toBeVisible();
  });
  it("cannot connect before the backend exists, and says so", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/administration/storage", <StorageLocationsPage />);
    const drive = screen.getByRole("article", { name: "Google 雲端硬碟 A" });
    expect(within(drive).getByText("連線後才會顯示容量。")).toBeVisible();
    await user.click(
      within(drive).getByRole("button", { name: "連線「Google 雲端硬碟 A」" }),
    );
    expect(await screen.findByText(/儲存後端尚未啟用/)).toBeVisible();
    expect(within(drive).queryByRole("meter")).toBeNull();
  });
  it("shows provider-reported capacity and labels sample numbers", async () => {
    const user = userEvent.setup();
    const connector: DriveConnector = {
      demo: false,
      status: async () => ({
        state: "connected",
        usage: { usedBytes: 14.4 * GB, quotaBytes: 15 * GB },
        checkedAt: "2026-12-11T00:00:00Z",
      }),
      connect: async () => ({ ok: false, reason: "failed" }),
      disconnect: async () => ({ state: "disconnected" }),
    };
    renderAt(
      "/workspace/administration/storage",
      <StorageLocationsPage connector={connector} />,
    );
    const drive = screen.getByRole("article", { name: "Google 雲端硬碟 A" });
    expect(await within(drive).findByRole("meter")).toHaveAttribute(
      "aria-valuenow",
      "96",
    );
    expect(within(drive).getByText(/已停止存入新檔案/)).toBeVisible();
    expect(within(drive).queryByText(/示範數字/)).toBeNull();
    expect(screen.getByText(/快滿了/)).toBeVisible();

    await user.click(screen.getByRole("checkbox", { name: /示範/ }));
    expect(await within(drive).findByText(/示範數字/)).toBeVisible();
  });
});

describe("lab NAS storage", () => {
  it("reports NAS capacity and saves the plan to the NAS", async () => {
    const { nasConnector, saveNasLocations } = await import("./driveConnector");
    const seen: unknown[] = [];
    const calls: [string, RequestInit | undefined][] = [];
    const fetchImpl = (async (url: string, init?: RequestInit) => {
      calls.push([url, init]);
      return new Response(
        JSON.stringify({
          ok: true,
          volume: { totalBytes: 8e12, usedBytes: 2e12, freeBytes: 6e12 },
          folders: {
            thesis: {
              paths: ["實驗室網站/library/論文"],
              bytes: 5e6,
              files: 3,
            },
          },
          checkedAt: 1_800_000_000,
          locations: null,
          writable: true,
        }),
        { status: 200 },
      );
    }) as unknown as typeof fetch;
    const c = nasConnector((s) => seen.push(s), fetchImpl);
    const st = await c.status("nas");
    expect(st.state).toBe("connected");
    if (st.state === "connected") {
      expect(st.usage.quotaBytes).toBe(8e12);
      expect(st.usage.usedBytes).toBe(2e12);
    }
    expect(seen).toHaveLength(1);
    expect((await c.status("drive-2")).state).toBe("disconnected");
    expect(await saveNasLocations([{ id: "nas" }], fetchImpl)).toBe(true);
    expect(calls.at(-1)?.[1]?.method).toBe("PUT");
  });
});
