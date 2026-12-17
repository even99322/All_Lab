import { evaluateUpload, MAX_LOCAL_BYTES } from "./policy";
import type { ThesisDraft, ThesisMetadata } from "./types";
import { validSharing, privateSharing } from "./sharing";

const DATABASE = "qel-thesis-drafts-v1";
const STORE = "drafts";
const CHANGE_EVENT = "qel-thesis-drafts-change";

export type DraftStorageErrorCode =
  | "unavailable"
  | "quota"
  | "validation"
  | "integrity"
  | "duplicate"
  | "transaction";

export class DraftStorageError extends Error {
  readonly code: DraftStorageErrorCode;
  constructor(code: DraftStorageErrorCode, message: string) {
    super(message);
    this.name = "DraftStorageError";
    this.code = code;
  }
}

export class DuplicateDraftError extends DraftStorageError {
  constructor() {
    super("duplicate", "A local draft already contains this PDF.");
    this.name = "DuplicateDraftError";
  }
}

function invalid(message: string): never {
  throw new DraftStorageError("validation", message);
}

function hasControls(value: string, allowWhitespace: boolean): boolean {
  return Array.from(value).some((character) => {
    const code = character.charCodeAt(0);
    return (
      code === 127 ||
      (code < 32 && !(allowWhitespace && [9, 10, 13].includes(code)))
    );
  });
}

export function isThesisDate(value: unknown): value is string {
  if (
    typeof value !== "string" ||
    !/^\d{4}(?:-\d{2}(?:-\d{2})?)?$/.test(value)
  ) {
    return false;
  }
  const [year, month, day] = value.split("-").map(Number);
  if (!year || year < 1000 || year > 9999) return false;
  if (month === undefined) return true;
  if (month < 1 || month > 12) return false;
  if (day === undefined) return true;
  return day >= 1 && day <= new Date(Date.UTC(year, month, 0)).getUTCDate();
}

export function validateMetadata(value: ThesisMetadata): void {
  if (!value || typeof value !== "object") invalid("Missing thesis metadata.");
  if (!["undergraduate", "master", "doctorate"].includes(value.degree)) {
    invalid("Unknown thesis degree.");
  }
  for (const [key, maximum] of [
    ["title", 1000],
    ["author", 300],
    ["notes", 4000],
  ] as const) {
    const text = value[key];
    if (
      typeof text !== "string" ||
      text.length > maximum ||
      (key !== "notes" && !text.trim()) ||
      hasControls(text, true)
    ) {
      invalid(`Invalid ${key}.`);
    }
  }
  if (!isThesisDate(value.date)) invalid("Invalid thesis completion date.");
  if (value.sharing !== undefined && !validSharing(value.sharing)) {
    invalid("Invalid publication preference or missing explicit consent.");
  }
}

function isFileName(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.trim().length > 0 &&
    value.length <= 255 &&
    !/[\\/]/.test(value) &&
    !hasControls(value, false) &&
    value !== "." &&
    value !== ".."
  );
}

function isTimestamp(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(value) &&
    !Number.isNaN(Date.parse(value)) &&
    new Date(value).toISOString() === value
  );
}

function validateShape(draft: ThesisDraft): void {
  validateMetadata(draft);
  if (
    typeof draft.id !== "string" ||
    !/^[a-zA-Z0-9_-]{1,100}$/.test(draft.id) ||
    (draft.publicationId !== undefined &&
      (typeof draft.publicationId !== "string" ||
        !/^[a-zA-Z0-9_-]{1,100}$/.test(draft.publicationId))) ||
    !isFileName(draft.fileName) ||
    !isFileName(draft.originalName) ||
    !draft.file ||
    typeof draft.file.arrayBuffer !== "function" ||
    !Number.isSafeInteger(draft.file.size) ||
    draft.file.size <= 0 ||
    draft.file.size > MAX_LOCAL_BYTES ||
    !Number.isSafeInteger(draft.originalBytes) ||
    draft.originalBytes <= 0 ||
    draft.originalBytes > MAX_LOCAL_BYTES ||
    draft.storedBytes !== draft.file.size ||
    !Number.isSafeInteger(draft.pageCount) ||
    draft.pageCount < 1 ||
    draft.pageCount > 20_000 ||
    !["cover", "metadata", "manual"].includes(draft.titleSource) ||
    typeof draft.sha256 !== "string" ||
    !/^[a-f0-9]{64}$/.test(draft.sha256) ||
    !isTimestamp(draft.createdAt) ||
    !isTimestamp(draft.updatedAt) ||
    draft.updatedAt < draft.createdAt ||
    draft.storageStatus !== "local-pending"
  ) {
    invalid("Invalid local PDF record.");
  }
  const report = draft.compression;
  if (
    report !== null &&
    (!report ||
      report.originalBytes !== draft.originalBytes ||
      report.outputBytes !== draft.storedBytes ||
      !Number.isSafeInteger(report.imagesOptimized) ||
      report.imagesOptimized < 0 ||
      !["structure", "images"].includes(report.method) ||
      report.completed !== true)
  ) {
    invalid("Invalid compression report.");
  }
  if (report === null && draft.originalBytes !== draft.storedBytes) {
    invalid("A changed PDF requires its processing report.");
  }
  const decision = evaluateUpload(
    draft.degree,
    draft.originalBytes,
    draft.storedBytes,
    report?.completed === true,
  );
  if (!decision.allowed) invalid(`Upload policy rejected: ${decision.reason}.`);
}

export async function hashPdf(blob: Blob): Promise<string> {
  if (!globalThis.crypto?.subtle) {
    throw new DraftStorageError(
      "unavailable",
      "Secure file hashing is unavailable. Use HTTPS or localhost.",
    );
  }
  const hash = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(hash), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

/** Independent persistence check; does not trust the UI's upload button state. */
export async function validateDraft(draft: ThesisDraft): Promise<void> {
  validateShape(draft);
  const header = new TextDecoder("latin1").decode(
    await draft.file.slice(0, 1024).arrayBuffer(),
  );
  if (!/%PDF-(?:1\.[0-7]|2\.0)(?:\s|$)/.test(header)) {
    throw new DraftStorageError("integrity", "The file is not a PDF.");
  }
  if ((await hashPdf(draft.file)) !== draft.sha256) {
    throw new DraftStorageError(
      "integrity",
      "The PDF checksum does not match.",
    );
  }
}

function mapError(error: unknown): DraftStorageError {
  if (error instanceof DraftStorageError) return error;
  const name = error instanceof Error ? error.name : "";
  if (name === "ConstraintError") return new DuplicateDraftError();
  if (name === "QuotaExceededError") {
    return new DraftStorageError(
      "quota",
      "The browser's local storage is full.",
    );
  }
  if (
    ["SecurityError", "InvalidStateError", "NotAllowedError"].includes(name)
  ) {
    return new DraftStorageError(
      "unavailable",
      "Local storage is disabled or unavailable in this browser.",
    );
  }
  return new DraftStorageError(
    "transaction",
    "The local draft could not be saved.",
  );
}

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new DraftStorageError("unavailable", "IndexedDB is unavailable."));
      return;
    }
    let request: IDBOpenDBRequest;
    try {
      request = indexedDB.open(DATABASE, 1);
    } catch (error) {
      reject(mapError(error));
      return;
    }
    let settled = false;
    request.onupgradeneeded = () => {
      const store = request.result.createObjectStore(STORE, { keyPath: "id" });
      store.createIndex("sha256", "sha256", { unique: true });
    };
    request.onsuccess = () => {
      const database = request.result;
      database.onversionchange = () => database.close();
      if (settled) database.close();
      else {
        settled = true;
        resolve(database);
      }
    };
    request.onerror = () => {
      settled = true;
      reject(mapError(request.error));
    };
    request.onblocked = () => {
      settled = true;
      reject(
        new DraftStorageError("unavailable", "Close other tabs and try again."),
      );
    };
  });
}

function writeTransaction(database: IDBDatabase): IDBTransaction {
  try {
    return database.transaction(STORE, "readwrite", { durability: "strict" });
  } catch {
    return database.transaction(STORE, "readwrite");
  }
}

function announceChange(): void {
  if (typeof window !== "undefined")
    window.dispatchEvent(new Event(CHANGE_EVENT));
  if (typeof BroadcastChannel !== "undefined") {
    const channel = new BroadcastChannel(CHANGE_EVENT);
    channel.postMessage("changed");
    channel.close();
  }
}

export function subscribeDrafts(listener: () => void): () => void {
  if (typeof window !== "undefined")
    window.addEventListener(CHANGE_EVENT, listener);
  const channel =
    typeof BroadcastChannel === "undefined"
      ? null
      : new BroadcastChannel(CHANGE_EVENT);
  if (channel) channel.onmessage = () => listener();
  return () => {
    if (typeof window !== "undefined")
      window.removeEventListener(CHANGE_EVENT, listener);
    channel?.close();
  };
}

export async function listDrafts(): Promise<ThesisDraft[]> {
  const database = await openDatabase();
  try {
    return await new Promise<ThesisDraft[]>((resolve, reject) => {
      const transaction = database.transaction(STORE, "readonly");
      const request = transaction.objectStore(STORE).getAll();
      transaction.oncomplete = () => {
        try {
          const drafts = (request.result as ThesisDraft[]).map((draft) => ({
            ...draft,
            sharing: draft.sharing ?? privateSharing(),
          }));
          drafts.forEach(validateShape);
          resolve(
            drafts.sort((a, b) => b.updatedAt.localeCompare(a.updatedAt)),
          );
        } catch (error) {
          reject(mapError(error));
        }
      };
      transaction.onerror = () => reject(mapError(transaction.error));
      transaction.onabort = () => reject(mapError(transaction.error));
    });
  } finally {
    database.close();
  }
}

export async function saveDraft(draft: ThesisDraft): Promise<void> {
  await validateDraft(draft);
  const database = await openDatabase();
  try {
    await new Promise<void>((resolve, reject) => {
      const transaction = writeTransaction(database);
      let request: IDBRequest;
      try {
        request = transaction.objectStore(STORE).put(draft);
      } catch (error) {
        transaction.abort();
        reject(mapError(error));
        return;
      }
      let requestError: DOMException | null = null;
      request.onerror = () => {
        requestError = request.error;
      };
      transaction.oncomplete = () => resolve();
      transaction.onerror = () =>
        reject(mapError(requestError ?? transaction.error));
      transaction.onabort = () =>
        reject(mapError(requestError ?? transaction.error));
    });
    announceChange();
  } finally {
    database.close();
  }
}

export async function deleteDraft(id: string): Promise<void> {
  if (!/^[a-zA-Z0-9_-]{1,100}$/.test(id)) invalid("Invalid local draft ID.");
  const database = await openDatabase();
  try {
    await new Promise<void>((resolve, reject) => {
      const transaction = writeTransaction(database);
      transaction.objectStore(STORE).delete(id);
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(mapError(transaction.error));
      transaction.onabort = () => reject(mapError(transaction.error));
    });
    announceChange();
  } finally {
    database.close();
  }
}
