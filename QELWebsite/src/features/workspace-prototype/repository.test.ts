// @vitest-environment node
import { beforeEach, afterEach, describe, it, expect, vi } from "vitest";
import { IDBFactory, IDBObjectStore } from "fake-indexeddb";
import {
  IndexedPrototypeRepository,
  validateState,
  searchArticles,
  searchProjects,
  validDate,
} from "./repository";
import { createInitialState } from "./demo";
import {
  paragraph,
  emptyDocument,
  safeUrl,
  validateDocument,
  hydrateDocument,
  persistDocument,
  imageIds,
} from "./content";
import {
  LOCAL_MEMBER,
  MAX_FILE_BYTES,
  type Article,
  type Project,
  type Experiment,
  type Note,
  type Task,
  type LocalFile,
} from "./types";
let repo: IndexedPrototypeRepository;
beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  repo = new IndexedPrototypeRepository("p1-test", false);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const article = (title = "A method"): Partial<Article> => ({
  title,
  subtitle: "Description",
  author: "Local author",
  category: "physics",
  tags: ["test"],
  status: "draft",
  content: { type: "doc", content: [paragraph("Searchable scientific text")] },
  fileIds: [],
  relatedIds: [],
  references: [],
  labScene: "",
  favorite: false,
  history: [],
});
const project = (name = "Project"): Partial<Project> => ({
  name,
  description: "Local prototype",
  type: "research",
  category: "physics",
  status: "active",
  visibility: "assigned",
  members: [{ memberId: LOCAL_MEMBER, role: "owner" }],
  tags: ["local"],
  fileIds: [],
  sopIds: [],
});
async function newProject(name = "Project") {
  return repo.save("projects", undefined, project(name));
}
const experiment = (projectId: string): Partial<Experiment> => ({
  projectId,
  name: "Run",
  date: "2026-10-20",
  operator: "Local author",
  sample: "sample",
  instruments: ["VNA"],
  parameters: "Power=-10 dBm",
  notes: "Local record",
});
const note = (projectId: string): Partial<Note> => ({
  projectId,
  title: "Notebook",
  markdown: "# Method\n\n$g=0$",
  experimentIds: [],
  datasetIds: [],
  fileIds: [],
});
const task = (projectId: string): Partial<Task> => ({
  projectId,
  title: "Check references",
  description: "A real local action",
  memberId: LOCAL_MEMBER,
  due: "2026-10-22",
  priority: "normal",
  status: "todo",
  resourceType: "",
  resourceId: "",
});
const file = () =>
  new File(["time,note\n0,Demo only\n1,Not experimental data"], "demo.csv", {
    type: "text/csv",
  });
const meta = {
  category: "physics" as const,
  tags: ["demo"],
  author: "Local author",
  description: "Test file",
};
const transaction = (state: unknown) =>
  new Promise<void>((resolve, reject) => {
    const r = indexedDB.open("p1-test", 1);
    r.onsuccess = () => {
      const db = r.result,
        tx = db.transaction("metadata", "readwrite");
      tx.objectStore("metadata").put(state, "workspace");
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onabort = () => reject(tx.error);
    };
  });
describe("atomic local knowledge and project repositories", () => {
  it("starts without invented measurements and retains stable identifiers on reload", async () => {
    const s = await repo.load();
    expect(s.projects).toEqual([]);
    const id = await repo.saveArticle(undefined, article());
    const reload = new IndexedPrototypeRepository("p1-test", false);
    expect((await reload.load()).articles[0]?.id).toBe(id);
    expect((await reload.load()).articles[0]?.content).toEqual(
      article().content,
    );
  });
  it("creates, reads, updates and deletes an article with revision snapshots", async () => {
    const id = await repo.saveArticle(undefined, article());
    await repo.saveArticle(id, { title: "Revised" }, 1);
    let s = await repo.load();
    expect(s.articles[0]).toMatchObject({
      id,
      title: "Revised",
      revision: 2,
      status: "draft",
    });
    expect(s.articles[0]?.history[0]?.title).toBe("A method");
    await repo.remove("articles", id, 2);
    s = await repo.load();
    expect(s.articles).toHaveLength(0);
  });
  it.each(["review", "published", "archived"] as const)(
    "stores the %s prototype lifecycle without public sync",
    async (status) => {
      const id = await repo.saveArticle(undefined, article());
      await repo.saveArticle(id, { status }, 1);
      expect((await repo.load()).articles[0]?.status).toBe(status);
    },
  );
  it("rejects stale article edits and preserves both committed content and history", async () => {
    const id = await repo.saveArticle(undefined, article());
    await repo.saveArticle(id, { title: "Other tab" }, 1);
    await expect(
      repo.saveArticle(id, { title: "Stale" }, 1),
    ).rejects.toMatchObject({ code: "conflict" });
    expect((await repo.load()).articles[0]?.title).toBe("Other tab");
  });
  it("serializes two independent instance creations without losing either record", async () => {
    await repo.load();
    const other = new IndexedPrototypeRepository("p1-test", false);
    await Promise.all([
      repo.saveArticle(undefined, article("One")),
      other.saveArticle(undefined, article("Two")),
    ]);
    expect((await repo.load()).articles.map((a) => a.title).sort()).toEqual([
      "One",
      "Two",
    ]);
  });
  it("keeps favorites across reload without rewriting content history", async () => {
    const id = await repo.saveArticle(undefined, article());
    await repo.favorite(id);
    const s = await repo.load();
    expect(s.articles[0]?.favorite).toBe(true);
    expect(s.articles[0]?.revision).toBe(1);
    await repo.favorite(id);
    expect((await repo.load()).articles[0]?.favorite).toBe(false);
  });
  it("combines article body/category/author/tag search, filters and sort", async () => {
    await repo.saveArticle(undefined, article("Beta"));
    await repo.saveArticle(undefined, {
      ...article("Alpha"),
      category: "software",
      tags: ["analysis"],
    });
    const s = await repo.load();
    expect(
      searchArticles(s, "scientific", "physics", "draft", "title").map(
        (a) => a.title,
      ),
    ).toEqual(["Beta"]);
    expect(
      searchArticles(s, "local author", "", "", "title").map((a) => a.title),
    ).toEqual(["Alpha", "Beta"]);
    expect(searchArticles(s, "analysis", "software", "", "title")).toHaveLength(
      1,
    );
    expect(searchArticles(s, "missing", "", "", "updated")).toHaveLength(0);
  });
  it("creates, edits, archives and deletes projects without deleting source files", async () => {
    const id = await newProject(),
      f = await repo.addFile(file(), meta);
    await repo.save("projects", id, { fileIds: [f], status: "archived" }, 1);
    expect((await repo.load()).projects[0]?.status).toBe("archived");
    await repo.remove("projects", id, 2);
    expect((await repo.blob(f)).size).toBe(file().size);
  });
  it("searches project membership and filters mine vs all prototype projects", async () => {
    await repo.load();
    const s = createInitialState(true);
    expect(searchProjects(s, "Giant", "active", "title")).toHaveLength(1);
    expect(searchProjects(s, "", "active", "updated", true)).toHaveLength(2);
    expect(searchProjects(s, "", "archived", "updated")).toHaveLength(0);
  });
  it("supports experiment CRUD with real user parameters", async () => {
    const p = await newProject(),
      id = await repo.save("experiments", undefined, experiment(p));
    await repo.save("experiments", id, { parameters: "Power=-20 dBm" }, 1);
    expect((await repo.load()).experiments[0]?.parameters).toBe(
      "Power=-20 dBm",
    );
    await repo.remove("experiments", id, 2);
    expect((await repo.load()).experiments).toHaveLength(0);
  });
  it("registers actual dataset metadata without synthesizing binary arrays", async () => {
    const p = await newProject(),
      f = await repo.addFile(new File(["\x89HDF\r\n\x1a\n"], "demo.h5"), meta);
    await repo.save("datasets", undefined, {
      projectId: p,
      name: "HDF registration",
      fileId: f,
      experimentId: "",
      classification: "original",
      parentId: "",
      tags: [],
      notes: "",
    });
    const s = await repo.load();
    expect(s.datasets[0]).not.toHaveProperty("spectrum");
    expect(s.files[0]).toMatchObject({
      name: "demo.h5",
      size: 9,
      kind: "file",
    });
    expect(s.projects[0]?.fileIds).toContain(f);
  });
  it("links experiment → dataset → analysis note and task; deleting experiment clears associations", async () => {
    const p = await newProject(),
      e = await repo.save("experiments", undefined, experiment(p)),
      f = await repo.addFile(file(), meta);
    const d = await repo.save("datasets", undefined, {
      projectId: p,
      name: "Data",
      fileId: f,
      experimentId: e,
      classification: "original",
      parentId: "",
      tags: [],
      notes: "",
    });
    await repo.save("notes", undefined, {
      ...note(p),
      experimentIds: [e],
      datasetIds: [d],
    });
    await repo.save("tasks", undefined, {
      ...task(p),
      resourceType: "experiment",
      resourceId: e,
    });
    await repo.remove("experiments", e);
    const s = await repo.load();
    expect(s.datasets[0]?.experimentId).toBe("");
    expect(s.notes[0]?.experimentIds).toEqual([]);
    expect(s.notes[0]?.datasetIds).toEqual([d]);
    expect(s.tasks[0]?.resourceId).toBe("");
  });
  it("rejects cross-project dataset/experiment links without partial writes", async () => {
    const p = await newProject(),
      q = await newProject("Other"),
      e = await repo.save("experiments", undefined, experiment(q)),
      f = await repo.addFile(file(), meta);
    await expect(
      repo.save("datasets", undefined, {
        projectId: p,
        name: "Invalid",
        fileId: f,
        experimentId: e,
        classification: "original",
        parentId: "",
        tags: [],
        notes: "",
      }),
    ).rejects.toMatchObject({ code: "reference" });
    expect(
      (await repo.load()).projects.find((x) => x.id === p)?.fileIds,
    ).toEqual([]);
  });
  it("supports notebook CRUD and Markdown persistence", async () => {
    const p = await newProject(),
      n = await repo.save("notes", undefined, note(p));
    await repo.save("notes", n, { markdown: "## Updated\n\n**Method**" }, 1);
    expect((await repo.load()).notes[0]?.markdown).toContain("**Method**");
    await repo.remove("notes", n, 2);
    expect((await repo.load()).notes).toHaveLength(0);
  });
  it("records actual task completion and supports reassignment/edit/delete", async () => {
    const p = await newProject(),
      t = await repo.save("tasks", undefined, task(p));
    await repo.save("tasks", t, { status: "done" }, 1);
    const s = await repo.load();
    expect(s.activity[0]).toMatchObject({
      action: "task.completed",
      projectId: p,
      label: "Check references",
    });
    await repo.remove("tasks", t, 2);
    expect((await repo.load()).tasks).toHaveLength(0);
  });
  it("allows only one owner and clears removed member task assignments", async () => {
    const p = await newProject();
    await repo.addMember(p, "Example", "editor");
    let s = await repo.load();
    const m = s.members.find((x) => x.name === "Demo · Example")!;
    const t = await repo.save("tasks", undefined, {
      ...task(p),
      memberId: m.id,
    });
    await repo.memberRole(p, m.id, "owner");
    await expect(repo.memberRole(p, m.id, "remove")).rejects.toMatchObject({
      code: "reference",
    });
    await repo.memberRole(p, LOCAL_MEMBER, "owner");
    await repo.memberRole(p, m.id, "remove");
    s = await repo.load();
    expect(s.tasks.find((x) => x.id === t)?.memberId).toBe("");
    expect(
      s.projects[0]?.members.filter((x) => x.role === "owner"),
    ).toHaveLength(1);
  });
  it("cascades a project delete across local records while retaining attachment bytes", async () => {
    const p = await newProject(),
      e = await repo.save("experiments", undefined, experiment(p)),
      f = await repo.addFile(file(), meta);
    await repo.save("datasets", undefined, {
      projectId: p,
      name: "Data",
      fileId: f,
      experimentId: e,
      classification: "original",
      parentId: "",
      tags: [],
      notes: "",
    });
    await repo.save("notes", undefined, note(p));
    await repo.save("tasks", undefined, task(p));
    await repo.remove("projects", p);
    const s = await repo.load();
    for (const key of [
      "projects",
      "experiments",
      "datasets",
      "notes",
      "tasks",
    ] as const)
      expect(s[key]).toHaveLength(0);
    expect((await repo.blob(f)).size).toBeGreaterThan(0);
  });
  it("removes related-article/SOP references when deleting an article", async () => {
    const a = await repo.saveArticle(undefined, article()),
      b = await repo.saveArticle(undefined, {
        ...article("Related"),
        relatedIds: [a],
      });
    const p = await repo.save("projects", undefined, {
      ...project(),
      sopIds: [a],
    });
    await repo.remove("articles", a);
    const s = await repo.load();
    expect(s.articles.find((x) => x.id === b)?.relatedIds).toEqual([]);
    expect(s.projects.find((x) => x.id === p)?.sopIds).toEqual([]);
  });
});
describe("storage, file integrity and recovery", () => {
  it("stores actual Blob bytes, SHA-256 and file size", async () => {
    const f = file(),
      id = await repo.addFile(f, meta),
      s = await repo.load();
    expect(await (await repo.blob(id)).text()).toBe(await f.text());
    expect(s.files[0]?.size).toBe(f.size);
    expect(s.files[0]?.hash).toMatch(/^[a-f0-9]{64}$/);
  });
  it("rejects duplicate bytes regardless of filename", async () => {
    await repo.addFile(file(), meta);
    await expect(
      repo.addFile(new File([await file().text()], "renamed.csv"), meta),
    ).rejects.toMatchObject({ code: "duplicate" });
    expect((await repo.load()).files).toHaveLength(1);
  });
  it("rejects oversize files before storage mutation", async () => {
    await expect(
      repo.addFile(
        new File([new Uint8Array(MAX_FILE_BYTES + 1)], "big.bin"),
        meta,
      ),
    ).rejects.toMatchObject({ code: "quota" });
    expect((await repo.load()).files).toHaveLength(0);
  });
  it("protects referenced bytes until explicit unlink then deletes the file", async () => {
    const f = await repo.addFile(file(), meta),
      a = await repo.saveArticle(undefined, { ...article(), fileIds: [f] });
    await expect(repo.remove("files", f)).rejects.toMatchObject({
      code: "in-use",
    });
    expect((await repo.blob(f)).size).toBeGreaterThan(0);
    await repo.saveArticle(a, { fileIds: [] }, 1);
    await repo.remove("files", f);
    await expect(repo.blob(f)).rejects.toMatchObject({ code: "reference" });
  });
  it("aborts a quota-failed save without changing prior committed records", async () => {
    await repo.saveArticle(undefined, article());
    const original = IDBObjectStore.prototype.put;
    vi.spyOn(IDBObjectStore.prototype, "put").mockImplementation(function (
      this: IDBObjectStore,
      ...args: Parameters<IDBObjectStore["put"]>
    ) {
      if (this.name === "metadata")
        throw new DOMException("Full", "QuotaExceededError");
      return original.apply(this, args);
    });
    await expect(
      repo.saveArticle(undefined, article("Lost?")),
    ).rejects.toMatchObject({ code: "quota" });
    vi.restoreAllMocks();
    expect((await repo.load()).articles.map((x) => x.title)).toEqual([
      "A method",
    ]);
  });
  it("reports unavailable IndexedDB rather than pretending a save succeeded", async () => {
    vi.stubGlobal("indexedDB", undefined);
    await expect(repo.load()).rejects.toMatchObject({ code: "unavailable" });
  });
  it("preserves unknown schema data and permits raw recovery export", async () => {
    await repo.load();
    const unknown = { schemaVersion: 999, original: "keep this" };
    await transaction(unknown);
    await expect(repo.load()).rejects.toMatchObject({ code: "version" });
    expect(await repo.raw()).toEqual(unknown);
  });
  it("preserves corrupted data until an explicit reset", async () => {
    await repo.load();
    await transaction(null);
    await expect(repo.load()).rejects.toMatchObject({ code: "corrupt" });
    expect(await repo.raw()).toBeNull();
    await repo.reset(false);
    expect((await repo.load()).articles).toEqual([]);
  });
  it("reset clears only this prototype database and removes its file bytes", async () => {
    const f = await repo.addFile(file(), meta);
    await repo.reset(true);
    const s = await repo.load();
    expect(s.articles).toHaveLength(5);
    expect(s.projects).toHaveLength(3);
    expect(s.articles.every((a) => a.demo)).toBe(true);
    expect(s.activity[0]?.action).toBe("demo.loaded");
    expect(s.datasets).toEqual([]);
    await expect(repo.blob(f)).rejects.toMatchObject({ code: "reference" });
  });
  it("keeps external links as metadata rather than fake uploaded bytes", async () => {
    const id = await repo.save("files", undefined, {
      name: "Video reference",
      description: "Link only",
      author: "Local",
      category: "videos",
      tags: [],
      kind: "video",
      url: "https://example.org/video",
      size: 0,
      hash: "",
      mime: "video-link",
    } as Partial<LocalFile>);
    await expect(repo.blob(id)).rejects.toMatchObject({ code: "reference" });
  });
});
describe("validation boundaries", () => {
  it.each(["2024-02-29", "2026-10-20"])("accepts real dates %s", (v) =>
    expect(validDate(v)).toBe(true),
  );
  it.each(["2026-02-29", "2026-02-31", "2026-13-01", "today"])(
    "rejects invalid dates %s",
    (v) => expect(validDate(v)).toBe(false),
  );
  it.each([
    "javascript:alert(1)",
    "data:text/html,a",
    "//example.org",
    "https://user:secret@example.org",
  ])("rejects unsafe link %s", (url) => expect(safeUrl(url, true)).toBe(false));
  it("rejects duplicate IDs, orphan data and a project without an owner", () => {
    const s = createInitialState(true);
    s.projects[0]!.members = [];
    expect(() => validateState(s)).toThrow();
    const d = createInitialState(true);
    d.articles.push(d.articles[0]!);
    expect(() => validateState(d)).toThrow();
  });
  it("rejects executable document structures and persisted image URLs", () => {
    expect(() =>
      validateDocument({ type: "script", text: "alert(1)" }),
    ).toThrow();
    expect(() =>
      validateDocument({
        type: "doc",
        content: [
          {
            type: "image",
            attrs: { src: "https://example.org/a.png", resourceId: "a" },
          },
        ],
      }),
    ).toThrow();
  });
  it("hydrates only local image references and strips temporary URLs before persistence", () => {
    const doc = {
      type: "doc",
      content: [
        { type: "image", attrs: { resourceId: "local-image", alt: "Lab" } },
      ],
    };
    expect(imageIds(doc)).toEqual(["local-image"]);
    const view = hydrateDocument(doc, { "local-image": "blob:temporary" });
    expect(view.content?.[0]?.attrs?.src).toBe("blob:temporary");
    expect(persistDocument(view)).toEqual(doc);
    expect(emptyDocument().type).toBe("doc");
  });
  it("rejects malicious document links without losing existing data", async () => {
    const id = await repo.saveArticle(undefined, article());
    await expect(
      repo.saveArticle(
        id,
        {
          content: {
            type: "doc",
            content: [
              {
                type: "paragraph",
                content: [
                  {
                    type: "text",
                    text: "unsafe",
                    marks: [
                      { type: "link", attrs: { href: "javascript:alert(1)" } },
                    ],
                  },
                ],
              },
            ],
          },
        },
        1,
      ),
    ).rejects.toMatchObject({ code: "validation" });
    expect((await repo.load()).articles[0]?.title).toBe("A method");
  });
});

describe("file deletion atomicity and original metadata", () => {
  it("unlinks its own project and deletes original bytes in the same transaction", async () => {
    const f = await repo.addFile(file(), meta),
      p = await newProject();
    await repo.save("projects", p, { fileIds: [f] }, 1);
    await repo.remove("files", f, 1, p);
    const s = await repo.load();
    expect(s.files).toEqual([]);
    expect(s.projects[0]?.fileIds).toEqual([]);
    expect(s.projects[0]?.revision).toBe(3);
    await expect(repo.blob(f)).rejects.toMatchObject({ code: "reference" });
  });
  it("rolls back the project unlink and bytes when another resource needs the file", async () => {
    const f = await repo.addFile(file(), meta),
      p = await newProject();
    await repo.save("projects", p, { fileIds: [f] }, 1);
    await repo.saveArticle(undefined, { ...article(), fileIds: [f] });
    await expect(repo.remove("files", f, 1, p)).rejects.toMatchObject({
      code: "in-use",
    });
    const s = await repo.load();
    expect(s.projects[0]?.fileIds).toEqual([f]);
    expect(s.projects[0]?.revision).toBe(2);
    expect(await (await repo.blob(f)).text()).toContain("Demo only");
  });
  it("allows metadata rename while preserving original hash, size and type", async () => {
    const f = await repo.addFile(file(), meta),
      old = (await repo.load()).files[0]!;
    await repo.save("files", f, { name: "renamed.csv" }, 1);
    await expect(
      repo.save("files", f, { hash: "forged" }, 2),
    ).rejects.toMatchObject({ code: "validation" });
    await expect(repo.save("files", f, { size: 1 }, 2)).rejects.toMatchObject({
      code: "validation",
    });
    const saved = (await repo.load()).files[0]!;
    expect(saved.name).toBe("renamed.csv");
    expect(saved.hash).toBe(old.hash);
    expect(saved.size).toBe(old.size);
  });
  it("rejects metadata-only imitation of an uploaded local file", async () => {
    await expect(
      repo.save("files", undefined, {
        name: "not-uploaded.csv",
        url: "",
        kind: "text",
      }),
    ).rejects.toMatchObject({ code: "validation" });
    expect((await repo.load()).files).toEqual([]);
  });
});
