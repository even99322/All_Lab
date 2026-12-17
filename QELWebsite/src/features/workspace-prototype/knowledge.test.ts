// @vitest-environment node
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { IDBFactory } from "fake-indexeddb";
import { IndexedPrototypeRepository, validateState } from "./repository";
import { createInitialState } from "./demo";
import {
  knowledgeLocation,
  matchesKnowledge,
  scopeLocation,
  knowledgeUrl,
} from "./knowledge";
import type { KnowledgeLocation } from "./types";
let repo: IndexedPrototypeRepository;
beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  repo = new IndexedPrototypeRepository("knowledge-test", true);
});
afterEach(() => vi.unstubAllGlobals());
const meta = {
  category: "papers" as const,
  tags: ["method"],
  author: "Test author",
  description: "Actual test attachment",
};
it("opens a legacy v1 store without rewriting data or losing articles", async () => {
  await repo.load();
  const legacy = createInitialState(true);
  delete legacy.knowledgeFolders;
  for (const a of legacy.articles) delete a.location;
  await new Promise<void>((resolve, reject) => {
    const q = indexedDB.open("knowledge-test", 1);
    q.onsuccess = () => {
      const db = q.result,
        tx = db.transaction("metadata", "readwrite");
      tx.objectStore("metadata").put(legacy, "workspace");
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onerror = () => reject(tx.error);
    };
    q.onerror = () => reject(q.error);
  });
  const before = JSON.stringify(legacy),
    state = await repo.load();
  validateState(state);
  expect(knowledgeLocation(state.articles[0]!)).toEqual({
    area: "instruments",
    instrumentId: "",
  });
  expect(
    state.articles.filter((a) =>
      matchesKnowledge(a, { area: "projects", target: "unfiled" }),
    ),
  ).toHaveLength(4);
  expect(
    state.articles.filter((a) =>
      matchesKnowledge(a, { area: "", target: "bogus" }),
    ),
  ).toHaveLength(5);
  expect(JSON.stringify(state)).toBe(before);
  expect(await repo.raw()).toEqual(legacy);
});
it("creates an independent folder, renames it by stable ID and reloads it", async () => {
  const before = await repo.load();
  const id = await repo.saveKnowledgeFolder(undefined, "Interference reading");
  await repo.saveKnowledgeFolder(id, "Coherent absorption", 1);
  const state = await new IndexedPrototypeRepository(
    "knowledge-test",
    false,
  ).load();
  expect(state.knowledgeFolders).toHaveLength(1);
  expect(state.knowledgeFolders![0]).toMatchObject({
    id,
    name: "Coherent absorption",
    revision: 2,
    demo: false,
  });
  expect(state.projects).toEqual(before.projects);
});
it("moves knowledge across areas while retaining body, history, favorites, links and attachment bytes", async () => {
  const folderId = await repo.saveKnowledgeFolder(undefined, "Methods"),
    s = await repo.load(),
    a = s.articles[0]!;
  const f = await repo.addFile(
    new File(["source bytes\n"], "method.txt", { type: "text/plain" }),
    meta,
  );
  await repo.saveArticle(
    a.id,
    { fileIds: [f], relatedIds: [s.articles[1]!.id], favorite: true },
    1,
  );
  await repo.saveArticle(a.id, { location: { area: "projects", folderId } }, 2);
  const reload = new IndexedPrototypeRepository("knowledge-test", false),
    next = await reload.load(),
    moved = next.articles.find((x) => x.id === a.id)!;
  expect(moved).toMatchObject({
    location: { area: "projects", folderId },
    content: a.content,
    favorite: true,
    fileIds: [f],
    relatedIds: [s.articles[1]!.id],
    revision: 3,
  });
  expect(moved.history).toHaveLength(2);
  expect(await (await reload.blob(f)).text()).toBe("source bytes\n");
  expect(matchesKnowledge(moved, { area: "projects", target: folderId })).toBe(
    true,
  );
  expect(matchesKnowledge(moved, { area: "instruments", target: "vna" })).toBe(
    false,
  );
});
it("moves attachments independently without changing their immutable bytes or content category", async () => {
  const folderId = await repo.saveKnowledgeFolder(undefined, "Resources");
  const id = await repo.addFile(
    new File(["immutable"], "record.txt", { type: "text/plain" }),
    { ...meta, location: { area: "instruments", instrumentId: "quantum" } },
  );
  const before = (await repo.load()).files[0]!;
  await repo.save("files", id, { location: { area: "projects", folderId } }, 1);
  expect((await repo.load()).files[0]).toMatchObject({
    location: { area: "projects", folderId },
    category: "papers",
    hash: before.hash,
    size: before.size,
  });
  expect(await (await repo.blob(id)).text()).toBe("immutable");
});
it("deleting a folder unfiles its contents and preserves article attachments and Workstation records", async () => {
  const folderId = await repo.saveKnowledgeFolder(
      undefined,
      "Disposable folder",
    ),
    before = await repo.load(),
    a = before.articles[0]!;
  const f = await repo.addFile(
    new File(["keep this"], "kept.txt", { type: "text/plain" }),
    { ...meta, location: { area: "projects", folderId } },
  );
  await repo.saveArticle(
    a.id,
    { location: { area: "projects", folderId }, fileIds: [f] },
    1,
  );
  await repo.removeKnowledgeFolder(folderId, 1);
  const next = await repo.load();
  validateState(next);
  expect(next.knowledgeFolders).toEqual([]);
  expect(next.articles).toHaveLength(5);
  expect(next.projects).toEqual(before.projects);
  expect(next.articles[0]).toMatchObject({
    content: a.content,
    fileIds: [f],
    location: { area: "projects", folderId: "" },
    revision: 3,
  });
  expect(next.files[0]).toMatchObject({
    location: { area: "projects", folderId: "" },
    revision: 2,
  });
  expect(await (await repo.blob(f)).text()).toBe("keep this");
});
it("Workstation project edits/deletion cannot rename/delete independent Academy folders", async () => {
  const folderId = await repo.saveKnowledgeFolder(undefined, "CPA reading"),
    before = await repo.load();
  await repo.saveArticle(
    before.articles[0]!.id,
    { location: { area: "projects", folderId } },
    1,
  );
  await repo.save(
    "projects",
    "demo-project-1",
    { name: "Different workstation name" },
    1,
  );
  await repo.remove("projects", "demo-project-1", 2);
  expect((await repo.load()).knowledgeFolders).toEqual(before.knowledgeFolders);
  expect((await repo.load()).articles[0]?.location).toEqual({
    area: "projects",
    folderId,
  });
});
it.each(["Methods", " methods ", "Ｍｅｔｈｏｄｓ"])(
  "rejects duplicate folder names atomically: %s",
  async (name) => {
    await repo.saveKnowledgeFolder(undefined, "Methods");
    const before = await repo.load();
    await expect(
      repo.saveKnowledgeFolder(undefined, name),
    ).rejects.toMatchObject({ code: "duplicate" });
    expect(await repo.load()).toEqual(before);
  },
);
it("rejects empty/oversize folder names and stale rename/delete without data loss", async () => {
  const id = await repo.saveKnowledgeFolder(undefined, "First");
  await repo.saveKnowledgeFolder(id, "Second", 1);
  const before = await repo.load();
  await expect(
    repo.saveKnowledgeFolder(undefined, "   "),
  ).rejects.toMatchObject({ code: "validation" });
  await expect(
    repo.saveKnowledgeFolder(undefined, "x".repeat(121)),
  ).rejects.toMatchObject({ code: "validation" });
  await expect(
    repo.saveKnowledgeFolder(id, "Old edit", 1),
  ).rejects.toMatchObject({ code: "conflict" });
  await expect(repo.removeKnowledgeFolder(id, 1)).rejects.toMatchObject({
    code: "conflict",
  });
  expect(await repo.load()).toEqual(before);
});
it.each([
  { area: "instruments", instrumentId: "unknown" },
  { area: "projects", folderId: "missing" },
  { area: "instruments", instrumentId: "dc", folderId: "" },
  { area: "other", folderId: "" },
  null,
])("rejects invalid placement without committing: %j", async (location) => {
  const before = await repo.load();
  await expect(
    repo.saveArticle(
      before.articles[0]!.id,
      { location: location as KnowledgeLocation },
      1,
    ),
  ).rejects.toBeDefined();
  expect(await repo.load()).toEqual(before);
});
it("a stale article move cannot overwrite a newer body/location", async () => {
  const a = (await repo.load()).articles[0]!;
  await repo.saveArticle(
    a.id,
    {
      title: "Newer edit",
      location: { area: "instruments", instrumentId: "dc" },
    },
    1,
  );
  await expect(
    repo.saveArticle(a.id, { location: { area: "projects", folderId: "" } }, 1),
  ).rejects.toMatchObject({ code: "conflict" });
  expect((await repo.load()).articles[0]).toMatchObject({
    title: "Newer edit",
    location: { area: "instruments", instrumentId: "dc" },
    revision: 2,
  });
});
it("unknown URL targets remain unfiled defaults and content categories stay orthogonal", () => {
  const s = createInitialState(true);
  expect(
    scopeLocation({ area: "projects", target: "not-a-folder" }, s),
  ).toEqual({ area: "projects", folderId: "" });
  expect(scopeLocation({ area: "instruments", target: "dc" }, s)).toEqual({
    area: "instruments",
    instrumentId: "dc",
  });
  expect(knowledgeUrl({ area: "projects", folderId: "" })).toBe(
    "/workspace/academy?area=projects&target=unfiled&tab=all",
  );
  const a = {
    ...s.articles[0]!,
    category: "papers" as const,
    location: { area: "instruments", instrumentId: "dc" } as const,
  };
  expect(matchesKnowledge(a, { area: "instruments", target: "dc" })).toBe(true);
  expect(a.category).toBe("papers");
});
