import { emptyJournal, type Journal } from "./journal";

/**
 * Browser-local storage for project journals (one record per project), like
 * the rest of the workstation prototype. Not shared between people or
 * devices until the real backend exists.
 */
export const JOURNAL_DB = "qel-journal-v1";
const STORE = "journals";
const memory = new Map<string, Journal>();

function open(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    if (typeof indexedDB === "undefined") return resolve(null);
    const req = indexedDB.open(JOURNAL_DB, 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE))
        req.result.createObjectStore(STORE);
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(null);
    req.onblocked = () => resolve(null);
  });
}

export async function loadJournal(projectId: string): Promise<Journal> {
  const db = await open();
  if (!db) return memory.get(projectId) ?? emptyJournal(projectId);
  return new Promise((resolve, reject) => {
    const req = db
      .transaction(STORE, "readonly")
      .objectStore(STORE)
      .get(projectId);
    req.onsuccess = () => {
      db.close();
      resolve((req.result as Journal | undefined) ?? emptyJournal(projectId));
    };
    req.onerror = () => {
      db.close();
      reject(req.error);
    };
  });
}

export async function saveJournal(j: Journal): Promise<void> {
  const db = await open();
  if (!db) {
    memory.set(j.projectId, j);
    return;
  }
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).put(j, j.projectId);
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      db.close();
      reject(tx.error);
    };
  });
}

/** Downscale and re-encode an image so journals stay small (~0.3 MB each). */
export async function compressImage(
  file: File,
): Promise<{ dataUrl: string; bytes: number }> {
  const raw = await new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = reject;
      el.src = raw;
    });
    const scale = Math.min(1, 1600 / Math.max(img.width, img.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.width * scale);
    canvas.height = Math.round(img.height * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("no canvas");
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.8);
    return { dataUrl, bytes: Math.round((dataUrl.length * 3) / 4) };
  } catch {
    return { dataUrl: raw, bytes: file.size };
  }
}
