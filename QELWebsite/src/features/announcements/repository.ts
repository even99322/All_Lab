import {
  AnnouncementError,
  emptySnapshot,
  publicProjection,
  validateAnnouncement,
  validateSnapshot,
  type Announcement,
  type Snapshot,
} from "./model";
export const ANNOUNCEMENTS_DB = "qel-announcements-v1";
export const CHANGE_EVENT = "qel-announcements-changed";
const KEY = "snapshot";
/** Dedicated stores: guest readers request only `public`, never `workspace`.
 * This is browser-local persistence, NOT an authentication or privacy boundary.
 */
export class AnnouncementRepository {
  constructor(
    private database = ANNOUNCEMENTS_DB,
    private notify = true,
  ) {}
  private open(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
      if (typeof indexedDB === "undefined") {
        reject(new AnnouncementError("storage"));
        return;
      }
      let settled = false;
      const request = indexedDB.open(this.database, 1);
      const fail = () => {
        settled = true;
        reject(
          new AnnouncementError(
            request.error?.name === "VersionError" ? "version" : "storage",
          ),
        );
      };
      request.onupgradeneeded = () => {
        request.result.createObjectStore("workspace");
        request.result.createObjectStore("public");
      };
      request.onblocked = () => {
        settled = true;
        reject(new AnnouncementError("storage"));
      };
      request.onerror = fail;
      request.onsuccess = () => {
        if (settled) {
          request.result.close();
          return;
        }
        if (
          !["workspace", "public"].every((name) =>
            request.result.objectStoreNames.contains(name),
          )
        ) {
          request.result.close();
          reject(new AnnouncementError("corrupt"));
          return;
        }
        request.result.onversionchange = () => request.result.close();
        resolve(request.result);
      };
    });
  }
  async read(scope: "workspace" | "public"): Promise<Snapshot> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      let value: Snapshot;
      let issue: unknown;
      const tx = db.transaction(scope, "readonly");
      const req = tx.objectStore(scope).get(KEY);
      req.onsuccess = () => {
        try {
          value =
            req.result === undefined
              ? emptySnapshot()
              : validateSnapshot(req.result, scope === "public");
        } catch (e) {
          issue = e;
          tx.abort();
        }
      };
      tx.oncomplete = () => {
        db.close();
        resolve(value);
      };
      tx.onabort = tx.onerror = () => {
        db.close();
        reject(issue ?? new AnnouncementError("storage"));
      };
    });
  }
  async save(input: Announcement, expectedRevision: number): Promise<Snapshot> {
    const item = validateAnnouncement(input),
      db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(["workspace", "public"], "readwrite");
      let result: Snapshot;
      let issue: unknown;
      const request = tx.objectStore("workspace").get(KEY);
      request.onsuccess = () => {
        try {
          const previous =
            request.result === undefined
              ? emptySnapshot()
              : validateSnapshot(request.result);
          if (previous.revision !== expectedRevision)
            throw new AnnouncementError("conflict");
          const exists = previous.items.some((row) => row.id === item.id);
          if (!exists && previous.items.length >= 100)
            throw new AnnouncementError("limit");
          const saved = { ...item, updatedAt: new Date().toISOString() };
          result = {
            schemaVersion: 1,
            revision: previous.revision + 1,
            items: exists
              ? previous.items.map((row) => (row.id === item.id ? saved : row))
              : [...previous.items, saved],
          };
          tx.objectStore("workspace").put(result, KEY);
          tx.objectStore("public").put(publicProjection(result), KEY);
        } catch (e) {
          issue = e;
          tx.abort();
        }
      };
      tx.oncomplete = () => {
        db.close();
        if (this.notify) announceChange();
        resolve(result);
      };
      tx.onabort = tx.onerror = () => {
        db.close();
        reject(issue ?? new AnnouncementError("storage"));
      };
    });
  }
}
export const announcementRepository = new AnnouncementRepository();
function announceChange() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(CHANGE_EVENT));
  try {
    const channel = new BroadcastChannel(CHANGE_EVENT);
    channel.postMessage("changed");
    channel.close();
  } catch {
    /* focus refresh remains available */
  }
}
export function subscribeAnnouncements(refresh: () => void) {
  window.addEventListener(CHANGE_EVENT, refresh);
  window.addEventListener("focus", refresh);
  let channel: BroadcastChannel | undefined;
  try {
    channel = new BroadcastChannel(CHANGE_EVENT);
    channel.onmessage = refresh;
  } catch {
    /* same-tab events and focus still work */
  }
  return () => {
    window.removeEventListener(CHANGE_EVENT, refresh);
    window.removeEventListener("focus", refresh);
    channel?.close();
  };
}
