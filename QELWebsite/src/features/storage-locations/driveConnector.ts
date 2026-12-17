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
