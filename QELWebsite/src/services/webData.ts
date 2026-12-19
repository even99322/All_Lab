/**
 * Website data served by the NAS gateway (qel-web, see LabControl/labhub/webdata.py):
 * profiles, avatars, the member list, graduation, alumni cards and their versions.
 * Everything is stored in the NAS website folder `edits/`; nothing stays in the browser.
 */
import type { ProfileDraft } from "../features/profile-settings/profile";

export class WebDataError extends Error {
  constructor(
    public status: number,
    public reason: string,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(
  method: string,
  url: string,
  body?: unknown,
  fetchImpl: typeof fetch = fetch,
): Promise<T> {
  const init: RequestInit = {
    method,
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  };
  if (body instanceof Blob) {
    init.body = body;
    (init.headers as Record<string, string>)["Content-Type"] =
      body.type || "application/octet-stream";
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] =
      "application/json";
  }
  let r: Response;
  try {
    r = await fetchImpl(url, init);
  } catch {
    throw new WebDataError(0, "unavailable", "network");
  }
  const d = (await r.json().catch(() => null)) as
    (T & { ok?: boolean; error?: string; reason?: string }) | null;
  if (!r.ok || !d || d.ok === false)
    throw new WebDataError(
      r.status,
      d?.reason || (r.status === 404 ? "unavailable" : "error"),
      d?.error || `HTTP ${r.status}`,
    );
  return d;
}

export type ProfileRecordServer = {
  schemaVersion: 1;
  revision: number;
  updatedAt: string;
  card: string;
  data: ProfileDraft;
};
export type ProfileResponse = {
  card: string | null;
  role: string;
  record: ProfileRecordServer | null;
  writable: boolean;
};
export type AlumniFieldsServer = {
  photo: string;
  tag: string;
  graduatedYear: string;
  now: string;
  links: { label: string; url: string }[];
};
export type AlumniEntryServer = {
  version: number;
  current: AlumniFieldsServer | null;
  at: string;
  by: string;
  versions: { at: string; by: string; fields: AlumniFieldsServer | null }[];
  /** Sent by the shared alumni account; public only after staff approve. */
  pending?: { fields: AlumniFieldsServer; at: string; by: string };
};
export type ServerRosterPerson = {
  id: string;
  name: string;
  account: string;
  email: string;
  role: "member" | "staff";
  status: "active" | "suspended" | "alumni";
  announcementEmail: boolean;
};
export type ServerRoster = {
  revision: number;
  people: ServerRosterPerson[];
  writable?: boolean;
  alumniAccount?: string;
  /** a card a new member made on first save that looks like an existing one */
  duplicates?: { from: string; into: string; name: string; account: string }[];
};
export type ServerAudit = {
  at: string;
  by: string;
  action: string;
  target: string;
  detail: string;
};
export type HubAccount = {
  username: string;
  display_name: string;
  disabled: boolean;
  owner: boolean;
  card: string | null;
  cardName: string;
  suggest?: string;
};
export type HubAccounts = {
  fetchedAt: number | null;
  accounts: HubAccount[];
  suggestions: Record<string, string>;
  alumniAccount: string;
  live: boolean;
};

export type PeopleOverlay = {
  version: 1;
  profiles: Record<string, { data: ProfileDraft; updatedAt: string }>;
  status: Record<string, "alumni">;
  added: string[];
  alumni: Record<string, AlumniFieldsServer>;
};

export const webData = {
  profile: () => call<ProfileResponse>("GET", "/api/web/profile"),
  saveProfile: (revision: number, data: ProfileDraft) =>
    call<{ card: string; record: ProfileRecordServer }>(
      "PUT",
      "/api/web/profile",
      { revision, data },
    ),
  uploadAvatar: (file: Blob) =>
    call<{ url: string }>("POST", "/api/web/profile/avatar", file),
  alumni: () =>
    call<{
      cards: Record<string, AlumniEntryServer>;
      ids: string[];
      writable: boolean;
      needsApproval: boolean;
      pending: number;
    }>("GET", "/api/web/alumni"),
  saveAlumni: (id: string, fields: AlumniFieldsServer, version: number) =>
    call<{ entry: AlumniEntryServer; pending?: boolean }>(
      "PUT",
      "/api/web/alumni/" + encodeURIComponent(id),
      { fields, version },
    ),
  reviewAlumni: (id: string, approve: boolean) =>
    call<{ entry: AlumniEntryServer }>(
      "POST",
      "/api/web/alumni/" +
        encodeURIComponent(id) +
        (approve ? "/approve" : "/reject"),
      {},
    ),
  uploadAlumniPhoto: (id: string, file: Blob) =>
    call<{ url: string }>(
      "POST",
      "/api/web/alumni/" + encodeURIComponent(id) + "/photo",
      file,
    ),
  restoreAlumni: (id: string, at: string) =>
    call<{ entry: AlumniEntryServer }>(
      "POST",
      "/api/web/alumni/" + encodeURIComponent(id) + "/restore",
      { at },
    ),
  roster: () => call<ServerRoster>("GET", "/api/web/roster"),
  mergeCards: (from: string, into: string) =>
    call<ServerRoster>("POST", "/api/web/roster/merge", { from, into }),
  saveRoster: (revision: number, people: ServerRosterPerson[]) =>
    call<ServerRoster>("PUT", "/api/web/roster", { revision, people }),
  audit: () => call<{ entries: ServerAudit[] }>("GET", "/api/web/audit"),
  accounts: () => call<HubAccounts>("GET", "/api/web/accounts"),
};

/** Same-site media written by the gateway (avatars, alumni photos). */
export const MEDIA_PREFIX = "/api/web/media/";
export const isMediaUrl = (v: string) =>
  v.startsWith(MEDIA_PREFIX) &&
  /^[a-z0-9][a-z0-9-]{0,100}\.(png|jpg|webp)$/.test(
    v.slice(MEDIA_PREFIX.length),
  );
