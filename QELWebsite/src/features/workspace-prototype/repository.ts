import type {
  PrototypeState,
  Collection,
  EntityMap,
  LocalFile,
  Project,
  Activity,
  DocumentNode,
  KnowledgeFolder,
} from "./types";
import {
  PrototypeError,
  MAX_FILE_BYTES,
  MAX_TOTAL_BYTES,
  MAX_METADATA_BYTES,
  categories,
  LOCAL_MEMBER,
} from "./types";
import { validateDocument, imageIds, safeUrl, documentText } from "./content";
import { createInitialState } from "./demo";
import { categoryNames } from "./labels";
const STATE = "metadata",
  BLOBS = "files",
  KEY = "workspace";
function fail(
  code: ConstructorParameters<typeof PrototypeError>[0],
  message: string,
): never {
  throw new PrototypeError(code, message);
}
function text(x: unknown, max = 20000): x is string {
  return (
    typeof x === "string" &&
    x.length <= max &&
    !Array.from(x).some((c) => {
      const n = c.charCodeAt(0);
      return n === 127 || (n < 32 && ![9, 10, 13].includes(n));
    })
  );
}
function required(x: unknown, max = 200) {
  return text(x, max) && x.trim().length > 0;
}
function unique(xs: string[]) {
  return new Set(xs).size === xs.length;
}
export function validDate(s: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s + "T00:00:00Z");
  return Number.isFinite(+d) && d.toISOString().slice(0, 10) === s;
}
export function validateState(s: PrototypeState): void {
  if (!s || typeof s !== "object") fail("corrupt", "Missing prototype data");
  if (s.schemaVersion !== 1)
    fail("version", "Unsupported schema; existing data is preserved");
  if (!Number.isSafeInteger(s.revision) || s.revision < 1)
    fail("corrupt", "Invalid revision");
  const all = [
    "articles",
    "files",
    "members",
    "projects",
    "experiments",
    "datasets",
    "notes",
    "tasks",
    "activity",
  ] as const;
  for (const key of all) {
    const rows = s[key];
    if (!Array.isArray(rows) || rows.length > (key === "activity" ? 250 : 500))
      fail("validation", "Invalid collection or item limit");
    if (
      !rows.every((x) => x && required(x.id, 100)) ||
      !unique(rows.map((x) => x.id))
    )
      fail("duplicate", "Duplicate identifiers");
  }
  for (const key of all.filter((x) => !["members", "activity"].includes(x)))
    for (const row of s[key] as EntityMap[Collection][]) {
      if (
        !Number.isSafeInteger(row.revision) ||
        row.revision < 1 ||
        !Number.isFinite(Date.parse(row.createdAt)) ||
        !Number.isFinite(Date.parse(row.updatedAt)) ||
        typeof row.demo !== "boolean"
      )
        fail("validation", "Invalid entity metadata");
    }
  const exists = (key: Collection | "members", id: string) =>
    s[key].some((x) => x.id === id);
  const strings = (xs: unknown, max = 80) =>
    Array.isArray(xs) &&
    xs.length <= max &&
    xs.every((x) => text(x, 200)) &&
    unique(xs);
  const refs = (key: Collection | "members", xs: string[]) =>
    strings(xs) && xs.every((id) => exists(key, id));
  const category = (c: unknown) => categories.includes(c as never);
  const validateLocation = (location: unknown) => {
    if (location === undefined) return; // Existing v1 data remains valid without migration.
    if (!location || typeof location !== "object")
      fail("validation", "Invalid knowledge location");
    const l = location as Record<string, unknown>;
    if (
      l.area === "instruments" &&
      ["", "dc", "vna", "quantum"].includes(l.instrumentId as string) &&
      l.folderId === undefined
    )
      return;
    if (
      l.area === "projects" &&
      typeof l.folderId === "string" &&
      l.instrumentId === undefined
    ) {
      if (
        !l.folderId ||
        (s.knowledgeFolders ?? []).some((f) => f.id === l.folderId)
      )
        return;
      fail("reference", "Knowledge folder missing");
    }
    fail("validation", "Invalid knowledge location");
  };
  for (const m of s.members)
    if (!required(m.name, 120) || typeof m.demo !== "boolean")
      fail("validation", "Invalid member");
  if (!exists("members", LOCAL_MEMBER))
    fail("reference", "Local prototype author missing");
  if (s.knowledgeFolders !== undefined) {
    if (!Array.isArray(s.knowledgeFolders) || s.knowledgeFolders.length > 100)
      fail("validation", "Maximum 100 Academy folders");
    const names = new Set<string>(),
      ids = new Set<string>();
    for (const f of s.knowledgeFolders) {
      if (
        !f ||
        !required(f.id, 100) ||
        f.id === "unfiled" ||
        ids.has(f.id) ||
        !required(f.name, 120) ||
        !Number.isSafeInteger(f.revision) ||
        f.revision < 1 ||
        !Number.isFinite(Date.parse(f.createdAt)) ||
        !Number.isFinite(Date.parse(f.updatedAt)) ||
        typeof f.demo !== "boolean"
      )
        fail("validation", "Invalid Academy folder");
      const key = f.name
        .normalize("NFKC")
        .trim()
        .replace(/\s+/g, " ")
        .toLocaleLowerCase();
      if (names.has(key)) fail("duplicate", "Folder name already exists");
      names.add(key);
      ids.add(f.id);
    }
  }
  for (const a of s.articles) {
    validateLocation(a.location);
    if (
      !required(a.title) ||
      !text(a.subtitle, 1000) ||
      !required(a.author) ||
      !category(a.category) ||
      !strings(a.tags) ||
      !["draft", "review", "published", "archived"].includes(a.status) ||
      typeof a.favorite !== "boolean" ||
      !Array.isArray(a.references) ||
      a.references.length > 30 ||
      !a.references.every((u) => safeUrl(u)) ||
      ![
        "",
        "parameters",
        "waveguide",
        "yig",
        "cpa",
        "ep",
        "bic",
        "bandgap",
        "gse",
      ].includes(a.labScene)
    )
      fail("validation", "Invalid article");
    validateDocument(a.content);
    if (
      !refs("files", a.fileIds) ||
      !refs("articles", a.relatedIds) ||
      a.relatedIds.includes(a.id) ||
      !imageIds(a.content).every(
        (id) =>
          a.fileIds.includes(id) &&
          s.files.some((f) => f.id === id && f.kind === "image"),
      )
    )
      fail("reference", "Invalid article attachment or related article");
    if (!Array.isArray(a.history) || a.history.length > 10)
      fail("validation", "Invalid revision history");
    for (const h of a.history) validateDocument(h.content);
  }
  let total = 0;
  for (const f of s.files) {
    validateLocation(f.location);
    if (
      !required(f.name, 240) ||
      !text(f.description, 2000) ||
      !text(f.author, 200) ||
      !category(f.category) ||
      !strings(f.tags) ||
      !["pdf", "image", "video", "text", "url", "file"].includes(f.kind) ||
      !Number.isSafeInteger(f.size) ||
      f.size < 0 ||
      f.size > MAX_FILE_BYTES ||
      !text(f.mime, 200)
    )
      fail("validation", "Invalid file metadata");
    total += f.size;
    if (f.url) {
      if (
        !["url", "video"].includes(f.kind) ||
        !safeUrl(f.url) ||
        !/^https?:/.test(f.url) ||
        f.size !== 0
      )
        fail("validation", "Invalid external resource");
    } else if (!/^[a-f0-9]{64}$/.test(f.hash) || f.size === 0)
      fail("validation", "Missing file fingerprint");
  }
  if (total > MAX_TOTAL_BYTES)
    fail("quota", "Prototype attachment budget is 50 MiB");
  const projectFor = (id: string) => s.projects.find((p) => p.id === id);
  for (const p of s.projects) {
    if (
      !required(p.name) ||
      !text(p.description) ||
      !["research", "measurement", "software"].includes(p.type) ||
      !category(p.category) ||
      !["active", "paused", "completed", "archived"].includes(p.status) ||
      !["assigned", "lab"].includes(p.visibility) ||
      !strings(p.tags) ||
      !Array.isArray(p.members) ||
      !unique(p.members.map((m) => m.memberId)) ||
      p.members.filter((m) => m.role === "owner").length !== 1 ||
      !p.members.every(
        (m) =>
          exists("members", m.memberId) &&
          ["owner", "editor", "viewer"].includes(m.role),
      ) ||
      !refs("files", p.fileIds) ||
      !refs("articles", p.sopIds)
    )
      fail("reference", "Invalid project, owner or associated resource");
  }
  const scoped = (
    key: "experiments" | "datasets" | "notes",
    id: string,
    pid: string,
  ) => s[key].some((x) => x.id === id && x.projectId === pid);
  for (const e of s.experiments)
    if (
      !projectFor(e.projectId) ||
      !required(e.name) ||
      !validDate(e.date) ||
      !required(e.operator) ||
      !text(e.sample, 500) ||
      !strings(e.instruments) ||
      !text(e.parameters) ||
      !text(e.notes)
    )
      fail("validation", "Invalid experiment");
  for (const d of s.datasets) {
    if (
      !projectFor(d.projectId) ||
      !required(d.name) ||
      !exists("files", d.fileId) ||
      !s.files.some((f) => f.id === d.fileId && !f.url) ||
      !projectFor(d.projectId)!.fileIds.includes(d.fileId) ||
      !["original", "derived"].includes(d.classification) ||
      !strings(d.tags) ||
      !text(d.notes) ||
      (d.experimentId && !scoped("experiments", d.experimentId, d.projectId)) ||
      (d.parentId &&
        (!scoped("datasets", d.parentId, d.projectId) ||
          d.parentId === d.id)) ||
      (d.classification === "original" && d.parentId)
    )
      fail("reference", "Invalid dataset provenance");
    const seen = new Set([d.id]);
    let next = d.parentId;
    while (next) {
      if (seen.has(next)) fail("reference", "Dataset provenance cycle");
      seen.add(next);
      next = s.datasets.find((x) => x.id === next)?.parentId ?? "";
    }
  }
  for (const n of s.notes)
    if (
      !projectFor(n.projectId) ||
      !required(n.title) ||
      !text(n.markdown, 200000) ||
      !refs("files", n.fileIds) ||
      !strings(n.experimentIds) ||
      !n.experimentIds.every((id) => scoped("experiments", id, n.projectId)) ||
      !strings(n.datasetIds) ||
      !n.datasetIds.every((id) => scoped("datasets", id, n.projectId))
    )
      fail("reference", "Invalid notebook links");
  for (const t of s.tasks) {
    const p = projectFor(t.projectId);
    if (
      !p ||
      !required(t.title) ||
      !text(t.description) ||
      !["low", "normal", "high"].includes(t.priority) ||
      !["todo", "progress", "review", "done"].includes(t.status) ||
      (t.due && !validDate(t.due)) ||
      (t.memberId && !p.members.some((m) => m.memberId === t.memberId))
    )
      fail("validation", "Invalid task");
    if (t.resourceType) {
      const key = {
        experiment: "experiments",
        dataset: "datasets",
        note: "notes",
      }[t.resourceType] as "experiments" | "datasets" | "notes";
      if (!key || !scoped(key, t.resourceId, t.projectId))
        fail("reference", "Task resource belongs to another project");
    } else if (t.resourceId) fail("reference", "Task resource type missing");
  }
  for (const a of s.activity)
    if (
      !text(a.action, 100) ||
      !text(a.label, 500) ||
      !Number.isFinite(Date.parse(a.at)) ||
      typeof a.demo !== "boolean"
    )
      fail("validation", "Invalid activity");
  if (new TextEncoder().encode(JSON.stringify(s)).length > MAX_METADATA_BYTES)
    fail("quota", "Prototype text budget is 2 MiB");
}
export interface KnowledgeRepository {
  saveKnowledgeFolder(
    id: string | undefined,
    name: string,
    expected?: number,
  ): Promise<string>;
  removeKnowledgeFolder(id: string, expected: number): Promise<void>;
  saveArticle(
    id: string | undefined,
    values: Partial<EntityMap["articles"]>,
    expected?: number,
  ): Promise<string>;
  favorite(id: string): Promise<void>;
}
export interface ProjectRepository {
  save<K extends Collection>(
    kind: K,
    id: string | undefined,
    values: Partial<EntityMap[K]>,
    expected?: number,
  ): Promise<string>;
  remove(
    kind: Collection,
    id: string,
    expected?: number,
    unlinkProjectId?: string,
  ): Promise<void>;
}
export interface FileRepository {
  addFile(
    file: File,
    meta: Pick<
      LocalFile,
      "category" | "tags" | "author" | "description" | "location"
    >,
  ): Promise<string>;
  blob(id: string): Promise<Blob>;
}
export interface PrototypeRepository
  extends KnowledgeRepository, ProjectRepository, FileRepository {
  load(): Promise<PrototypeState>;
  reset(demo: boolean): Promise<void>;
  subscribe(fn: () => void): () => void;
  raw(): Promise<unknown>;
  addMember(
    projectId: string,
    name: string,
    role: "editor" | "viewer",
  ): Promise<void>;
  memberRole(
    projectId: string,
    memberId: string,
    role: "owner" | "editor" | "viewer" | "remove",
  ): Promise<void>;
}
function storageError(error: unknown): PrototypeError {
  if (error instanceof PrototypeError) return error;
  if (error instanceof DOMException && error.name === "QuotaExceededError")
    return new PrototypeError("quota", "Browser storage is full");
  return new PrototypeError(
    "transaction",
    "Local storage transaction failed; previous committed data is preserved",
  );
}
function id() {
  return crypto.randomUUID();
}
function activity(
  s: PrototypeState,
  action: string,
  row: {
    id: string;
    demo: boolean;
    name?: string;
    title?: string;
    projectId?: string;
  },
  at: string,
) {
  s.activity.unshift({
    id: id(),
    at,
    projectId: action.startsWith("project.") ? row.id : (row.projectId ?? ""),
    action,
    label: row.name ?? row.title ?? row.id,
    demo: row.demo,
  });
  s.activity = s.activity.slice(0, 250);
}
export class IndexedPrototypeRepository implements PrototypeRepository {
  private listeners = new Set<() => void>();
  private channel: BroadcastChannel | null = null;
  constructor(
    private database = "qel-workspace-prototype-v1",
    private seedDemo = true,
  ) {}
  subscribe(fn: () => void) {
    this.listeners.add(fn);
    if (
      this.listeners.size === 1 &&
      typeof window !== "undefined" &&
      window.BroadcastChannel
    ) {
      this.channel = new BroadcastChannel(this.database);
      this.channel.onmessage = () => this.listeners.forEach((x) => x());
    }
    return () => {
      this.listeners.delete(fn);
      if (!this.listeners.size) {
        this.channel?.close();
        this.channel = null;
      }
    };
  }
  private notify() {
    this.listeners.forEach((x) => x());
    this.channel?.postMessage({ changed: true });
  }
  private open(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
      if (typeof indexedDB === "undefined") {
        reject(new PrototypeError("unavailable", "IndexedDB unavailable"));
        return;
      }
      const request = indexedDB.open(this.database, 1);
      let blocked = false;
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STATE)) db.createObjectStore(STATE);
        if (!db.objectStoreNames.contains(BLOBS)) db.createObjectStore(BLOBS);
      };
      request.onblocked = () => {
        blocked = true;
        reject(
          new PrototypeError(
            "unavailable",
            "Another tab blocks storage initialization",
          ),
        );
      };
      request.onerror = () => reject(storageError(request.error));
      request.onsuccess = () => {
        if (blocked) {
          request.result.close();
          return;
        }
        resolve(request.result);
      };
    });
  }
  private async transaction<T>(
    change?: (s: PrototypeState, store: IDBObjectStore) => T,
  ): Promise<{ state: PrototypeState; result: T | undefined }> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      let state: PrototypeState, result: T | undefined, problem: unknown;
      const tx = db.transaction([STATE, BLOBS], "readwrite"),
        metadata = tx.objectStore(STATE),
        request = metadata.get(KEY);
      request.onsuccess = () => {
        try {
          state =
            request.result === undefined
              ? createInitialState(this.seedDemo)
              : request.result;
          validateState(state);
          if (change) {
            result = change(state, tx.objectStore(BLOBS));
            state.revision++;
            validateState(state);
          }
          if (change || request.result === undefined) metadata.put(state, KEY);
        } catch (e) {
          problem = e;
          tx.abort();
        }
      };
      tx.oncomplete = () => {
        db.close();
        if (change) this.notify();
        resolve({ state, result });
      };
      tx.onabort = () => {
        db.close();
        reject(storageError(problem ?? tx.error));
      };
      tx.onerror = () => {
        problem ??= tx.error;
      };
    });
  }
  async load() {
    return (await this.transaction()).state;
  }
  async raw() {
    const db = await this.open();
    return new Promise<unknown>((resolve, reject) => {
      const tx = db.transaction(STATE, "readonly"),
        request = tx.objectStore(STATE).get(KEY);
      request.onsuccess = () => resolve(request.result);
      tx.oncomplete = () => db.close();
      tx.onabort = () => {
        db.close();
        reject(storageError(tx.error));
      };
    });
  }
  async reset(demo: boolean) {
    const db = await this.open();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction([STATE, BLOBS], "readwrite");
      tx.objectStore(BLOBS).clear();
      tx.objectStore(STATE).put(createInitialState(demo), KEY);
      tx.oncomplete = () => {
        db.close();
        this.notify();
        resolve();
      };
      tx.onabort = () => {
        db.close();
        reject(storageError(tx.error));
      };
    });
  }
  async save<K extends Collection>(
    kind: K,
    entityId: string | undefined,
    values: Partial<EntityMap[K]>,
    expected?: number,
  ): Promise<string> {
    const { result } = await this.transaction((s) => {
      const rows = s[kind] as EntityMap[K][],
        old = entityId ? rows.find((x) => x.id === entityId) : undefined;
      if (entityId && !old) fail("reference", "Record no longer exists");
      if (old && expected !== undefined && old.revision !== expected)
        fail("conflict", "Record changed in another tab; reopen before saving");
      if (kind === "files") {
        if (!old && !(values as Partial<LocalFile>).url)
          fail(
            "validation",
            "Local file bytes must be registered through addFile",
          );
        if (old)
          for (const key of ["hash", "size", "mime", "kind", "url"] as const) {
            const v = (values as Partial<LocalFile>)[key];
            if (v !== undefined && v !== (old as LocalFile)[key])
              fail("validation", "Original file metadata is immutable");
          }
      }
      const at = new Date().toISOString();
      const row = {
        ...old,
        ...values,
        id: old?.id ?? id(),
        createdAt: old?.createdAt ?? at,
        updatedAt: at,
        revision: (old?.revision ?? 0) + 1,
        demo: old?.demo ?? false,
      } as EntityMap[K];
      if (kind === "articles") {
        const a = row as EntityMap["articles"],
          before = old as EntityMap["articles"] | undefined;
        a.fileIds = [...new Set([...a.fileIds, ...imageIds(a.content)])];
        a.history = before
          ? [
              {
                revision: before.revision,
                at: before.updatedAt,
                title: before.title,
                content: before.content,
              },
              ...before.history,
            ].slice(0, 10)
          : [];
      }
      if (kind === "datasets") {
        const d = row as EntityMap["datasets"],
          p = s.projects.find((x) => x.id === d.projectId);
        if (p && !p.fileIds.includes(d.fileId)) {
          p.fileIds.push(d.fileId);
          p.revision++;
          p.updatedAt = at;
        }
      }
      if (old) rows[rows.indexOf(old)] = row;
      else rows.push(row);
      activity(
        s,
        kind === "tasks" &&
          (row as EntityMap["tasks"]).status === "done" &&
          (old as EntityMap["tasks"] | undefined)?.status !== "done"
          ? "task.completed"
          : `${kind.slice(0, -1)}.${old ? "updated" : "created"}`,
        row,
        at,
      );
      return row.id;
    });
    return result!;
  }
  saveArticle(
    entityId: string | undefined,
    values: Partial<EntityMap["articles"]>,
    expected?: number,
  ) {
    return this.save("articles", entityId, values, expected);
  }
  async favorite(entityId: string) {
    await this.transaction((s) => {
      const a = s.articles.find((x) => x.id === entityId);
      if (!a) fail("reference", "Article missing");
      a.favorite = !a.favorite;
    });
  }
  async blob(entityId: string) {
    const db = await this.open();
    return new Promise<Blob>((resolve, reject) => {
      const tx = db.transaction(BLOBS, "readonly"),
        r = tx.objectStore(BLOBS).get(entityId);
      r.onsuccess = () => {
        if (r.result instanceof Blob) resolve(r.result);
        else
          reject(
            new PrototypeError(
              "reference",
              "Local file is missing; no cloud copy exists",
            ),
          );
      };
      tx.oncomplete = () => db.close();
      tx.onabort = () => {
        db.close();
        reject(storageError(tx.error));
      };
    });
  }
  async addFile(
    file: File,
    meta: Pick<
      LocalFile,
      "category" | "tags" | "author" | "description" | "location"
    >,
  ) {
    if (!file.size || file.size > MAX_FILE_BYTES)
      fail("quota", "Each local file must be 1 byte–10 MiB");
    const bytes = await file.arrayBuffer();
    if (!crypto.subtle)
      fail("unavailable", "Secure file fingerprinting unavailable");
    const hash = Array.from(
      new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
      (x) => x.toString(16).padStart(2, "0"),
    ).join("");
    const prefix = new Uint8Array(bytes.slice(0, 12));
    const pdf = new TextDecoder().decode(prefix).startsWith("%PDF-");
    const image =
      (prefix[0] === 137 &&
        prefix[1] === 80 &&
        prefix[2] === 78 &&
        prefix[3] === 71) ||
      (prefix[0] === 255 && prefix[1] === 216 && prefix[2] === 255) ||
      new TextDecoder().decode(prefix).startsWith("GIF8") ||
      (new TextDecoder().decode(prefix.slice(0, 4)) === "RIFF" &&
        new TextDecoder().decode(prefix.slice(8, 12)) === "WEBP");
    const kind = pdf
      ? "pdf"
      : image
        ? "image"
        : /\.(txt|md|csv|json|log)$/i.test(file.name)
          ? "text"
          : "file";
    const mime = pdf
      ? "application/pdf"
      : image
        ? prefix[0] === 137
          ? "image/png"
          : prefix[0] === 255
            ? "image/jpeg"
            : prefix[0] === 71
              ? "image/gif"
              : "image/webp"
        : kind === "text"
          ? "text/plain"
          : "application/octet-stream";
    const { result } = await this.transaction((s, store) => {
      if (s.files.some((x) => x.hash === hash))
        fail(
          "duplicate",
          "This file is already registered; select the existing resource",
        );
      const at = new Date().toISOString(),
        row: LocalFile = {
          ...meta,
          id: id(),
          name: file.name,
          mime,
          size: file.size,
          hash,
          kind,
          url: "",
          createdAt: at,
          updatedAt: at,
          revision: 1,
          demo: false,
        };
      s.files.push(row);
      store.put(new Blob([bytes], { type: mime }), row.id);
      activity(s, "file.created", row, at);
      return row.id;
    });
    return result!;
  }
  async saveKnowledgeFolder(
    folderId: string | undefined,
    name: string,
    expected?: number,
  ) {
    const { result } = await this.transaction((s) => {
      const folders = s.knowledgeFolders ?? (s.knowledgeFolders = []);
      const current = folderId
        ? folders.find((f) => f.id === folderId)
        : undefined;
      if (folderId && !current) fail("reference", "Academy folder missing");
      if (expected !== undefined && current?.revision !== expected)
        fail("conflict", "Folder changed; reload before saving");
      const at = new Date().toISOString();
      const folder: KnowledgeFolder = {
        id: current?.id ?? id(),
        name: name.trim(),
        revision: (current?.revision ?? 0) + 1,
        createdAt: current?.createdAt ?? at,
        updatedAt: at,
        demo: current?.demo ?? false,
      };
      if (current) folders.splice(folders.indexOf(current), 1, folder);
      else folders.push(folder);
      activity(s, "knowledge-folder.saved", folder, at);
      return folder.id;
    });
    return result!;
  }
  async removeKnowledgeFolder(folderId: string, expected: number) {
    await this.transaction((s) => {
      const folder = s.knowledgeFolders?.find((f) => f.id === folderId);
      if (!folder) fail("reference", "Academy folder missing");
      if (folder.revision !== expected)
        fail("conflict", "Folder changed; reload before deleting");
      const at = new Date().toISOString();
      for (const item of [...s.articles, ...s.files]) {
        if (
          item.location?.area === "projects" &&
          item.location.folderId === folderId
        ) {
          item.location = { area: "projects", folderId: "" };
          item.revision++;
          item.updatedAt = at;
        }
      }
      s.knowledgeFolders = s.knowledgeFolders!.filter((f) => f.id !== folderId);
      activity(s, "knowledge-folder.removed", folder, at);
    });
  }
  async remove(
    kind: Collection,
    entityId: string,
    expected?: number,
    unlinkProjectId?: string,
  ) {
    await this.transaction((s, store) => {
      const row = (s[kind] as EntityMap[Collection][]).find(
        (x) => x.id === entityId,
      );
      if (!row) fail("reference", "Record missing");
      if (expected !== undefined && row.revision !== expected)
        fail("conflict", "Record changed; reload before deleting");
      if (kind === "files" && unlinkProjectId) {
        const p = s.projects.find((x) => x.id === unlinkProjectId);
        if (!p || !p.fileIds.includes(entityId))
          fail("reference", "Project file link missing");
        p.fileIds = p.fileIds.filter((x) => x !== entityId);
        p.revision++;
        p.updatedAt = new Date().toISOString();
      }
      if (
        kind === "files" &&
        (s.articles.some(
          (a) =>
            a.fileIds.includes(entityId) ||
            a.history.some((h) => imageIds(h.content).includes(entityId)),
        ) ||
          s.projects.some((p) => p.fileIds.includes(entityId)) ||
          s.notes.some((n) => n.fileIds.includes(entityId)) ||
          s.datasets.some((d) => d.fileId === entityId))
      )
        fail(
          "in-use",
          "File is linked. Unlink it from articles, projects, notes and datasets first.",
        );
      if (kind === "files") store.delete(entityId);
      if (kind === "projects") {
        s.experiments = s.experiments.filter((x) => x.projectId !== entityId);
        s.datasets = s.datasets.filter((x) => x.projectId !== entityId);
        s.notes = s.notes.filter((x) => x.projectId !== entityId);
        s.tasks = s.tasks.filter((x) => x.projectId !== entityId);
      }
      if (kind === "articles") {
        s.articles.forEach(
          (a) => (a.relatedIds = a.relatedIds.filter((x) => x !== entityId)),
        );
        s.projects.forEach(
          (p) => (p.sopIds = p.sopIds.filter((x) => x !== entityId)),
        );
      }
      if (kind === "experiments") {
        s.datasets.forEach((d) => {
          if (d.experimentId === entityId) d.experimentId = "";
        });
        s.notes.forEach(
          (n) =>
            (n.experimentIds = n.experimentIds.filter((x) => x !== entityId)),
        );
      }
      if (kind === "datasets") {
        s.notes.forEach(
          (n) => (n.datasetIds = n.datasetIds.filter((x) => x !== entityId)),
        );
        s.datasets.forEach((d) => {
          if (d.parentId === entityId) d.parentId = "";
        });
      }
      if (["experiments", "datasets", "notes"].includes(kind))
        s.tasks.forEach((t) => {
          if (t.resourceId === entityId) {
            t.resourceId = "";
            t.resourceType = "";
          }
        });
      (s[kind] as EntityMap[Collection][]).splice(
        (s[kind] as EntityMap[Collection][]).findIndex(
          (x) => x.id === entityId,
        ),
        1,
      );
      activity(
        s,
        `${kind.slice(0, -1)}.removed`,
        row,
        new Date().toISOString(),
      );
    });
  }
  async addMember(projectId: string, name: string, role: "editor" | "viewer") {
    await this.transaction((s) => {
      const p = s.projects.find((x) => x.id === projectId);
      if (!p) fail("reference", "Project missing");
      if (!required(name, 100)) fail("validation", "Name required");
      const actual = "Demo · " + name.trim();
      if (s.members.some((m) => m.name.toLowerCase() === actual.toLowerCase()))
        fail("duplicate", "Demo member name already exists");
      const m = { id: id(), name: actual, demo: true };
      s.members.push(m);
      p.members.push({ memberId: m.id, role });
      p.revision++;
      p.updatedAt = new Date().toISOString();
      activity(s, "project.member-added", p, p.updatedAt);
    });
  }
  async memberRole(
    projectId: string,
    memberId: string,
    role: "owner" | "editor" | "viewer" | "remove",
  ) {
    await this.transaction((s) => {
      const p = s.projects.find((x) => x.id === projectId),
        m = p?.members.find((x) => x.memberId === memberId);
      if (!p || !m) fail("reference", "Project member missing");
      if (role === "remove") {
        if (m.role === "owner")
          fail("reference", "Assign a new owner before removing the owner");
        p.members = p.members.filter((x) => x !== m);
        s.tasks.forEach((t) => {
          if (t.projectId === projectId && t.memberId === memberId)
            t.memberId = "";
        });
      } else {
        if (role === "owner")
          p.members.forEach((x) => {
            if (x.role === "owner") x.role = "editor";
          });
        else if (m.role === "owner")
          fail("reference", "Assign a new owner first");
        m.role = role;
      }
      p.revision++;
      p.updatedAt = new Date().toISOString();
      activity(s, "project.members-updated", p, p.updatedAt);
    });
  }
}
export const prototypeRepository: PrototypeRepository =
  new IndexedPrototypeRepository();
export function searchArticles(
  state: PrototypeState,
  query: string,
  category: string,
  status: string,
  sort: string,
  favorites = false,
) {
  const q = query.trim().toLocaleLowerCase();
  return state.articles
    .filter(
      (a) =>
        (!category || a.category === category) &&
        (!status || a.status === status) &&
        (!favorites || a.favorite) &&
        (!q ||
          [
            a.title,
            a.subtitle,
            a.author,
            a.category,
            ...categoryNames[a.category],
            a.tags.join(" "),
            documentText(a.content),
          ]
            .join(" ")
            .toLocaleLowerCase()
            .includes(q)),
    )
    .sort((a, b) =>
      sort === "title"
        ? a.title.localeCompare(b.title)
        : sort === "created"
          ? b.createdAt.localeCompare(a.createdAt)
          : b.updatedAt.localeCompare(a.updatedAt),
    );
}
export function searchProjects(
  state: PrototypeState,
  query: string,
  status: string,
  sort: string,
  mine = false,
) {
  const q = query.trim().toLowerCase();
  return state.projects
    .filter(
      (p) =>
        (!status || p.status === status) &&
        (!mine || p.members.some((m) => m.memberId === LOCAL_MEMBER)) &&
        (!q ||
          [
            p.name,
            p.description,
            p.tags.join(" "),
            ...p.members.map(
              (m) => state.members.find((x) => x.id === m.memberId)?.name,
            ),
          ]
            .join(" ")
            .toLowerCase()
            .includes(q)),
    )
    .sort((a, b) =>
      sort === "title"
        ? a.name.localeCompare(b.name)
        : b.updatedAt.localeCompare(a.updatedAt),
    );
}
export function projectActivity(
  state: PrototypeState,
  project: Project,
): Activity[] {
  return state.activity.filter((a) => a.projectId === project.id);
}
export function removeImageFromDocument(
  doc: DocumentNode,
  fileId: string,
): DocumentNode {
  return {
    ...doc,
    ...(doc.content
      ? {
          content: doc.content
            .filter(
              (x) => !(x.type === "image" && x.attrs?.resourceId === fileId),
            )
            .map((x) => removeImageFromDocument(x, fileId)),
        }
      : {}),
  };
}
