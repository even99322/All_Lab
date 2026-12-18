import { GB, type Usage } from "./storageLocations";

/**
 * The single seam between the storage page and a future backend.
 * The backend (not this browser) holds provider tokens; the page only asks
 * for status, starts authorization and refreshes capacity.
 */
export type DriveStatus =
  | { state: "disconnected" }
  | {
      state: "connected";
      usage: NonNullable<Usage>;
      checkedAt: string;
    }
  | { state: "expired" };

export type ConnectResult =
  | { ok: true; status: DriveStatus }
  | { ok: false; reason: "unavailable" | "denied" | "failed" };

export interface DriveConnector {
  /** True only for clearly labeled sample data. */
  readonly demo: boolean;
  status(locationId: string): Promise<DriveStatus>;
  connect(locationId: string): Promise<ConnectResult>;
  disconnect(locationId: string): Promise<DriveStatus>;
}

/** Default until the backend exists: nothing is connected, connecting fails. */
export const pendingConnector: DriveConnector = {
  demo: false,
  status: async () => ({ state: "disconnected" }),
  connect: async () => ({ ok: false, reason: "unavailable" }),
  disconnect: async () => ({ state: "disconnected" }),
};

/** Sample figures for previewing the connected screen; never real capacity. */
const DEMO_USED_GB = [12.6, 0.4, 3.2, 0, 0, 0];

export function demoConnector(order: string[]): DriveConnector {
  const usageFor = (id: string): NonNullable<Usage> => {
    const index = Math.max(0, order.indexOf(id));
    return {
      usedBytes: (DEMO_USED_GB[index] ?? 0) * GB,
      quotaBytes: 15 * GB,
    };
  };
  const connected = (id: string): DriveStatus => ({
    state: "connected",
    usage: usageFor(id),
    checkedAt: new Date().toISOString(),
  });
  return {
    demo: true,
    status: async (id) => connected(id),
    connect: async (id) => ({ ok: true, status: connected(id) }),
    disconnect: async () => ({ state: "disconnected" }),
  };
}

export function formatGB(bytes: number): string {
  const gb = bytes / GB;
  return gb >= 10 ? gb.toFixed(0) : gb.toFixed(1);
}

/** What the NAS reports for each kind of file (folder and current size). */
export type NasFolder = {
  paths: string[];
  bytes: number;
  files: number;
  note?: string;
};
export type NasStorage = {
  volume: { totalBytes: number; usedBytes: number; freeBytes: number } | null;
  folders: Record<string, NasFolder>;
  checkedAt: number;
  locations: unknown;
  writable: boolean;
};

async function getStorage(
  fresh: boolean,
  fetchImpl: typeof fetch,
): Promise<NasStorage | null> {
  try {
    const r = await fetchImpl("/api/web/storage" + (fresh ? "?fresh=1" : ""), {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
    if (!r.ok) return null;
    return (await r.json()) as NasStorage;
  } catch {
    return null;
  }
}

/**
 * The lab NAS (qel-web `GET /api/web/storage`): always connected while the
 * gateway answers; capacity is the NAS volume's. Other drives stay pending.
 */
export function nasConnector(
  onStorage: (s: NasStorage) => void = () => {},
  fetchImpl: typeof fetch = fetch,
): DriveConnector {
  const statusOf = async (id: string, fresh = false): Promise<DriveStatus> => {
    if (id !== "nas") return { state: "disconnected" };
    const s = await getStorage(fresh, fetchImpl);
    if (!s || !s.volume) return { state: "disconnected" };
    onStorage(s);
    return {
      state: "connected",
      usage: { usedBytes: s.volume.usedBytes, quotaBytes: s.volume.totalBytes },
      checkedAt: new Date(s.checkedAt * 1000).toISOString(),
    };
  };
  return {
    demo: false,
    status: (id) => statusOf(id, true),
    connect: async (id) => {
      if (id !== "nas") return { ok: false, reason: "unavailable" };
      const status = await statusOf(id, true);
      return status.state === "connected"
        ? { ok: true, status }
        : { ok: false, reason: "failed" };
    },
    disconnect: (id) => statusOf(id),
  };
}

export async function saveNasLocations(
  locations: unknown,
  fetchImpl: typeof fetch = fetch,
): Promise<boolean> {
  try {
    const r = await fetchImpl("/api/web/storage", {
      method: "PUT",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ locations }),
    });
    return r.ok;
  } catch {
    return false;
  }
}

export function formatBytes(bytes: number): string {
  const u = ["B", "KB", "MB", "GB", "TB"];
  let n = bytes,
    i = 0;
  while (n >= 1000 && i < u.length - 1) {
    n /= 1000;
    i++;
  }
  return (i ? n.toFixed(n < 10 ? 1 : 0) : String(n)) + " " + u[i];
}
