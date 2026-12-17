// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IDBFactory, IDBObjectStore } from "fake-indexeddb";
import { AnnouncementRepository } from "./repository";
import {
  AnnouncementError,
  announcementArticle,
  emptySnapshot,
  newAnnouncement,
  publicProjection,
  validateAnnouncement,
  validateSnapshot,
  validDate,
  type Announcement,
  type Snapshot,
} from "./model";
let repo: AnnouncementRepository;
beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  repo = new AnnouncementRepository("ann-test", false);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const row = (
  id = "note-one",
  scope: Announcement["audience"] = "internal",
  status: Announcement["status"] = "published",
): Announcement => ({
  ...newAnnouncement(),
  id,
  title: { en: "A real entered title", "zh-TW": "手動公告" },
  body: { en: "Actual text", "zh-TW": "手動輸入的內容" },
  date: "2026-10-20",
  audience: scope,
  status,
});
async function raw(scope: "workspace" | "public", value?: unknown) {
  return new Promise<unknown>((resolve, reject) => {
    const request = indexedDB.open("ann-test", 1);
    request.onsuccess = () => {
      const db = request.result,
        tx = db.transaction(
          scope,
          value === undefined ? "readonly" : "readwrite",
        ),
        store = tx.objectStore(scope);
      const r =
        value === undefined
          ? store.get("snapshot")
          : store.put(value, "snapshot");
      tx.oncomplete = () => {
        db.close();
        resolve(r.result);
      };
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    };
    request.onerror = () => reject(request.error);
  });
}
describe("announcements: local atomic publication boundary", () => {
  it("starts empty without seeded news or identities; new entries default internal/draft", async () => {
    expect(await repo.read("workspace")).toEqual(emptySnapshot());
    expect(await repo.read("public")).toEqual(emptySnapshot());
    const d = newAnnouncement();
    expect(d.audience).toBe("internal");
    expect(d.status).toBe("draft");
    expect(d.title.en).toBe("");
    expect(await raw("workspace")).toBeUndefined();
  });
  it("keeps all scopes on the board, but persists only published public text in the guest store", async () => {
    let s = await repo.save(row("internal-secret"), 0);
    s = await repo.save(row("public-note", "public"), s.revision);
    await repo.save(row("public-draft", "public", "draft"), s.revision);
    expect((await repo.read("workspace")).items).toHaveLength(3);
    expect((await repo.read("public")).items.map((a) => a.id)).toEqual([
      "public-note",
    ]);
    expect(JSON.stringify(await raw("public"))).not.toMatch(
      /internal-secret|public-draft/,
    );
  });
  it("changes one ID from internal to public and back, without duplicates or stale public output", async () => {
    const a = row();
    let s = await repo.save(a, 0);
    s = await repo.save({ ...a, audience: "public" }, s.revision);
    expect((await repo.read("public")).items).toHaveLength(1);
    s = await repo.save(
      { ...a, audience: "public", status: "draft" },
      s.revision,
    );
    expect((await repo.read("public")).items).toHaveLength(0);
    s = await repo.save({ ...a, audience: "internal" }, s.revision);
    expect((await repo.read("public")).items).toHaveLength(0);
    expect(s.items).toHaveLength(1);
    expect(s.items[0]?.id).toBe(a.id);
  });
  it("persists edits and date/category across repository instances", async () => {
    const a = row("public", "public");
    const s = await repo.save(a, 0);
    await repo.save(
      {
        ...a,
        title: { en: "Updated", "zh-TW": "更新" },
        category: "event",
        date: "2026-10-21",
      },
      s.revision,
    );
    const another = new AnnouncementRepository("ann-test", false);
    expect((await another.read("public")).items[0]).toMatchObject({
      title: { en: "Updated" },
      date: "2026-10-21",
      category: "event",
    });
  });
  it("rejects stale writers and serializes simultaneous saves with compare-and-swap inside one IDB transaction", async () => {
    const results = await Promise.allSettled([
      repo.save(row("one", "public"), 0),
      repo.save(row("two", "public"), 0),
    ]);
    expect(results.filter((r) => r.status === "fulfilled")).toHaveLength(1);
    expect(results.filter((r) => r.status === "rejected")).toHaveLength(1);
    expect((await repo.read("workspace")).revision).toBe(1);
    expect((await repo.read("public")).items).toHaveLength(1);
    await expect(repo.save(row("stale"), 0)).rejects.toMatchObject({
      code: "conflict",
    });
  });
  it("rolls back BOTH stores if the public projection fails after the workspace put", async () => {
    const a = row("one", "public");
    await repo.save(a, 0);
    const before = await raw("workspace"),
      published = await raw("public");
    const put = IDBObjectStore.prototype.put;
    const spy = vi
      .spyOn(IDBObjectStore.prototype, "put")
      .mockImplementation(function (
        this: IDBObjectStore,
        ...args: Parameters<IDBObjectStore["put"]>
      ) {
        if (this.name === "public")
          throw new DOMException("Quota", "QuotaExceededError");
        return put.apply(this, args);
      });
    await expect(
      repo.save({ ...a, audience: "internal" }, 1),
    ).rejects.toBeDefined();
    spy.mockRestore();
    expect(await raw("workspace")).toEqual(before);
    expect(await raw("public")).toEqual(published);
  });
  it("rejects invalid input before committing and preserves the last good announcement", async () => {
    await repo.save(row(), 0);
    await expect(
      repo.save({ ...row(), date: "2026-02-30" }, 1),
    ).rejects.toMatchObject({ code: "validation" });
    expect((await repo.read("workspace")).revision).toBe(1);
    expect(validDate("2024-02-29")).toBe(true);
    expect(validDate("2025-02-29")).toBe(false);
  });
  it("preserves corrupt and newer-version workspace data without reset or overwrite", async () => {
    await repo.read("workspace");
    for (const value of [
      { schemaVersion: 9, revision: 1, items: [] },
      { schemaVersion: 1, revision: 1, items: [row(), row()] },
    ]) {
      await raw("workspace", value);
      await expect(repo.read("workspace")).rejects.toBeInstanceOf(
        AnnouncementError,
      );
      await expect(repo.save(row("new"), 1)).rejects.toBeDefined();
      expect(await raw("workspace")).toEqual(value);
    }
  });
  it("fails closed if a corrupt guest store contains internal or draft entries", async () => {
    await repo.read("public");
    for (const entry of [row(), row("draft", "public", "draft")]) {
      await raw("public", { schemaVersion: 1, revision: 1, items: [entry] });
      await expect(repo.read("public")).rejects.toMatchObject({
        code: "corrupt",
      });
    }
  });
  it("enforces the bounded item limit but allows editing an existing item", async () => {
    await repo.read("workspace");
    const items = Array.from({ length: 100 }, (_, i) => row("item-" + i));
    await raw("workspace", { schemaVersion: 1, revision: 1, items });
    await expect(repo.save(row("overflow"), 1)).rejects.toMatchObject({
      code: "limit",
    });
    expect(
      (await repo.save({ ...items[0]!, audience: "public" }, 1)).items,
    ).toHaveLength(100);
  });
  it("handles storage unavailable without reporting a successful save", async () => {
    vi.stubGlobal("indexedDB", undefined);
    await expect(repo.save(row(), 0)).rejects.toMatchObject({
      code: "storage",
    });
  });
});
describe("news projection, validation and language fallback", () => {
  it("projects only published public announcements and uses stable article IDs", () => {
    const a = row("one", "public");
    const article = announcementArticle(a);
    expect(article).toMatchObject({
      id: "lab-one",
      slug: "lab-one",
      category: "announcement",
      state: "published",
      visible: true,
      featured: false,
    });
    expect(article.body.en[0]).toMatchObject({
      type: "paragraph",
      text: { en: "Actual text" },
    });
    expect(() => announcementArticle(row())).toThrow();
    expect(() =>
      announcementArticle(row("draft", "public", "draft")),
    ).toThrow();
    expect(
      publicProjection({ schemaVersion: 1, revision: 1, items: [row(), a] })
        .items,
    ).toEqual([a]);
  });
  it("uses original text for an omitted translation without inventing a translation", () => {
    const a = {
      ...row("one", "public"),
      title: { en: "", "zh-TW": "原始標題" },
      body: { en: "", "zh-TW": "原始內容\n\n第二段" },
    };
    const article = announcementArticle(a);
    expect(article.title.en).toBe("原始標題");
    expect(article.body.en).toHaveLength(2);
    expect(article.summary.en).toBe("原始內容 第二段");
  });
  it("keeps user markup as text and drops unknown fields from the public projection", () => {
    const a = {
      ...row("one", "public"),
      body: { en: "<script>alert(1)</script>", "zh-TW": "正常內容" },
      privateNote: "must not persist",
    };
    expect(announcementArticle(a).body.en[0]).toMatchObject({
      text: { en: "<script>alert(1)</script>" },
    });
    expect(JSON.stringify(announcementArticle(a))).not.toContain(
      "must not persist",
    );
    expect(validateAnnouncement(a)).not.toHaveProperty("privateNote");
  });
  it.each([
    { title: { en: "", "zh-TW": "" } },
    {
      title: { en: "Only title", "zh-TW": "手動公告" },
      body: { en: "", "zh-TW": "內容" },
    },
    { audience: "all" },
    { status: "scheduled" },
    { id: "../unsafe" },
    { date: "2026-13-01" },
    { author: "bad\u0000" },
    { body: { en: "x".repeat(20001), "zh-TW": "內容" } },
  ])(
    "rejects invalid fields without loosening the public boundary: %s",
    (patch) => {
      expect(() => validateAnnouncement({ ...row(), ...patch })).toThrow();
    },
  );
  it("rejects unsupported schemas and malformed snapshots", () => {
    expect(() => validateSnapshot({ schemaVersion: 2 })).toThrow();
    expect(() =>
      validateSnapshot({ ...emptySnapshot(), revision: -1 }),
    ).toThrow();
    expect(() =>
      validateSnapshot({
        ...emptySnapshot(),
        items: [null],
      } as unknown as Snapshot),
    ).toThrow();
  });
});
