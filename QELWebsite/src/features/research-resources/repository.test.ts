// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";
import { IDBFactory, IDBObjectStore } from "fake-indexeddb";
import {
  deleteDraft,
  DraftStorageError,
  DuplicateDraftError,
  hashPdf,
  isThesisDate,
  listDrafts,
  saveDraft,
  validateDraft,
  validateMetadata,
} from "./repository";
import type { ThesisDraft } from "./types";

async function fixture(id = "first"): Promise<ThesisDraft> {
  const file = new Blob(["%PDF-1.7\nA tiny persistence fixture\n%%EOF"], {
    type: "application/pdf",
  });
  return {
    id,
    degree: "undergraduate",
    title: "Waveguide coupling",
    author: "王小明",
    date: "2026-06",
    notes: "A reference note.",
    file,
    fileName: "thesis.pdf",
    originalName: "thesis.pdf",
    originalBytes: file.size,
    storedBytes: file.size,
    sha256: await hashPdf(file),
    pageCount: 1,
    titleSource: "manual",
    compression: null,
    createdAt: "2026-10-16T01:00:00.000Z",
    updatedAt: "2026-10-16T01:00:00.000Z",
    storageStatus: "local-pending",
  };
}

beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
});

describe("thesis metadata validation", () => {
  it.each(["2024", "2024-02", "2024-02-29", "2026-12-31"])(
    "accepts %s completion precision",
    (date) => {
      expect(isThesisDate(date)).toBe(true);
    },
  );
  it.each([
    "2023-02-29",
    "2026-04-31",
    "2026-13",
    "2026-00",
    "",
    "2026-1-1",
    "2026-10-16T00:00:00Z",
  ])("rejects invalid completion date %s", (date) => {
    expect(isThesisDate(date)).toBe(false);
  });
  it("requires a real title, author and bounded notes", async () => {
    const draft = await fixture();
    expect(() => validateMetadata({ ...draft, title: "  " })).toThrow(
      DraftStorageError,
    );
    expect(() => validateMetadata({ ...draft, author: "" })).toThrow(
      DraftStorageError,
    );
    expect(() =>
      validateMetadata({ ...draft, notes: "x".repeat(4001) }),
    ).toThrow(DraftStorageError);
  });
});

describe("durable local drafts", () => {
  it("persists PDF bytes and metadata across independent connections, then deletes", async () => {
    const draft = await fixture();
    await saveDraft(draft);
    const [stored] = await listDrafts();
    expect(stored).toMatchObject({
      title: draft.title,
      author: draft.author,
      storageStatus: "local-pending",
    });
    expect(await stored?.file.text()).toBe(await draft.file.text());
    expect((await listDrafts())[0]?.sha256).toBe(draft.sha256);
    await deleteDraft(draft.id);
    expect(await listDrafts()).toEqual([]);
  });

  it("rejects duplicate content atomically without replacing another draft", async () => {
    const first = await fixture();
    await saveDraft(first);
    await expect(
      saveDraft({ ...first, id: "second", title: "Different name" }),
    ).rejects.toBeInstanceOf(DuplicateDraftError);
    expect((await listDrafts()).map((draft) => draft.title)).toEqual([
      first.title,
    ]);
  });

  it("can edit metadata for the same record without duplicating its PDF", async () => {
    const first = await fixture();
    await saveDraft(first);
    await saveDraft({
      ...first,
      notes: "Corrected note",
      updatedAt: "2026-10-16T02:00:00.000Z",
    });
    expect(await listDrafts()).toHaveLength(1);
    expect((await listDrafts())[0]?.notes).toBe("Corrected note");
  });

  it("maps quota rejection and retains the last committed data", async () => {
    const first = await fixture();
    await saveDraft(first);
    vi.spyOn(IDBObjectStore.prototype, "put").mockImplementationOnce(() => {
      throw new DOMException("Full", "QuotaExceededError");
    });
    await expect(
      saveDraft({ ...first, notes: "Not committed" }),
    ).rejects.toMatchObject({ code: "quota" });
    expect((await listDrafts())[0]?.notes).toBe(first.notes);
  });

  it("waits for transaction completion rather than reporting request success as saved", async () => {
    const first = await fixture();
    await saveDraft(first);
    const put = IDBObjectStore.prototype.put;
    vi.spyOn(IDBObjectStore.prototype, "put").mockImplementationOnce(function (
      this: IDBObjectStore,
      ...args: Parameters<typeof put>
    ) {
      const request = put.apply(this, args);
      request.addEventListener("success", () => this.transaction.abort());
      return request;
    });
    await expect(
      saveDraft({ ...first, notes: "Rolled back" }),
    ).rejects.toMatchObject({ code: "transaction" });
    expect((await listDrafts())[0]?.notes).toBe(first.notes);
  });

  it("reports disabled storage instead of pretending that a draft was saved", async () => {
    vi.stubGlobal("indexedDB", undefined);
    await expect(listDrafts()).rejects.toMatchObject({ code: "unavailable" });
  });

  it("independently validates checksum, header, byte counts and processing policy", async () => {
    const first = await fixture();
    await expect(
      validateDraft({ ...first, sha256: "0".repeat(64) }),
    ).rejects.toMatchObject({ code: "integrity" });
    const other = new Blob(["This is not a PDF"]);
    await expect(
      validateDraft({
        ...first,
        file: other,
        originalBytes: other.size,
        storedBytes: other.size,
        sha256: await hashPdf(other),
      }),
    ).rejects.toMatchObject({ code: "integrity" });
    await expect(
      saveDraft({ ...first, storedBytes: first.file.size + 1 }),
    ).rejects.toMatchObject({ code: "validation" });
    await expect(
      saveDraft({ ...first, originalBytes: 31_000_000 }),
    ).rejects.toMatchObject({ code: "validation" });
    await saveDraft({
      ...first,
      originalBytes: 31_000_000,
      compression: {
        originalBytes: 31_000_000,
        outputBytes: first.file.size,
        imagesOptimized: 0,
        method: "structure",
        completed: true,
      },
    });
    expect(await listDrafts()).toHaveLength(1);
  });
});
