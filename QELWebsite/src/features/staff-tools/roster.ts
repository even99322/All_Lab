/**
 * Members & allowlist (P05), browser-local preview only.
 *
 * The real allowlist, accounts and passwords belong to the sign-in backend
 * (handled by a senior lab member). This module only shapes the screens and
 * the rules they show; `rosterConnector` is where that backend plugs in.
 *
 * Rules shown here (decided 2026-12-03):
 * - staff add an email to the allowlist with a role before the person can
 *   sign in; no self sign-up;
 * - at most 30 active people (members + staff + permanent administrator);
 * - graduation switches a member to alumni in one step: stops internal
 *   sign-in, stops announcement email, moves the card to the alumni section
 *   and frees the seat; theses, journals and authorship are kept;
 * - every add, role change, suspension and graduation is written to an
 *   audit log.
 */
export type RosterRole = "member" | "staff" | "owner";
export type RosterStatus = "active" | "suspended" | "alumni";
export type RosterPerson = {
  id: string;
  name: string;
  /** Lab account (same as the paper library / platform); signs in to edit this card. */
  account?: string;
  email: string;
  role: RosterRole;
  status: RosterStatus;
  announcementEmail: boolean;
};
export type AuditEntry = {
  at: string;
  action:
    | "add"
    | "role"
    | "suspend"
    | "unsuspend"
    | "graduate"
    | "email"
    | "account"
    | "link"
    | "profile"
    | "avatar"
    | "alumni"
    | "restore";
  personId: string;
  detail: string;
};
export type Roster = { people: RosterPerson[]; audit: AuditEntry[] };

export const SEAT_LIMIT = 30;
export const STAFF_LIMIT = 2;
export const ROSTER_KEY = "qel-roster-preview-v1";

export class RosterError extends Error {
  constructor(
    public code:
      "email" | "duplicate" | "seats" | "staff" | "owner" | "state" | "account",
  ) {
    super(code);
  }
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const seatsUsed = (r: Roster) =>
  r.people.filter((p) => p.status === "active").length;
const log = (r: Roster, e: Omit<AuditEntry, "at">, at: string): Roster => ({
  ...r,
  audit: [{ ...e, at }, ...r.audit].slice(0, 200),
});

// Lab accounts come from the paper library and may be Chinese or Japanese.
const ACCOUNT = /^[^\s/\\<>"']{1,64}$/u;

export function addPerson(
  r: Roster,
  input: { name: string; email: string; role: RosterRole; account?: string },
  at: string,
  id: string,
): Roster {
  const email = input.email.trim().toLowerCase();
  const account = (input.account ?? "").trim();
  // An email (announcements) or a lab account (sign-in) is needed; both is fine.
  if (!email && !account) throw new RosterError("email");
  if (email && !EMAIL.test(email)) throw new RosterError("email");
  if (account && !ACCOUNT.test(account)) throw new RosterError("account");
  if (email && r.people.some((p) => p.email === email))
    throw new RosterError("duplicate");
  if (
    account &&
    r.people.some(
      (p) => (p.account ?? "").toLowerCase() === account.toLowerCase(),
    )
  )
    throw new RosterError("duplicate");
  if (seatsUsed(r) >= SEAT_LIMIT) throw new RosterError("seats");
  if (input.role === "owner") throw new RosterError("owner");
  if (
    input.role === "staff" &&
    r.people.filter((p) => p.role === "staff" && p.status === "active")
      .length >= STAFF_LIMIT
  )
    throw new RosterError("staff");
  const person: RosterPerson = {
    id,
    name: input.name.trim() || email || account,
    account,
    email,
    role: input.role,
    status: "active",
    announcementEmail: true,
  };
  return log(
    { ...r, people: [...r.people, person] },
    { action: "add", personId: id, detail: `${person.name} · ${input.role}` },
    at,
  );
}

export function setEmail(
  r: Roster,
  id: string,
  value: string,
  at: string,
): Roster {
  const email = value.trim().toLowerCase();
  if (email && !EMAIL.test(email)) throw new RosterError("email");
  if (email && r.people.some((p) => p.email === email && p.id !== id))
    throw new RosterError("duplicate");
  return log(
    { ...r, people: r.people.map((p) => (p.id === id ? { ...p, email } : p)) },
    { action: "email", personId: id, detail: email },
    at,
  );
}

export function setAccount(
  r: Roster,
  id: string,
  value: string,
  at: string,
): Roster {
  const account = value.trim();
  if (account && !ACCOUNT.test(account)) throw new RosterError("account");
  if (
    account &&
    r.people.some(
      (p) =>
        p.id !== id &&
        (p.account ?? "").toLowerCase() === account.toLowerCase(),
    )
  )
    throw new RosterError("duplicate");
  return log(
    {
      ...r,
      people: r.people.map((p) => (p.id === id ? { ...p, account } : p)),
    },
    { action: "account", personId: id, detail: account || "—" },
    at,
  );
}

export function setRole(
  r: Roster,
  id: string,
  role: RosterRole,
  at: string,
): Roster {
  const p = r.people.find((x) => x.id === id);
  if (!p || p.status !== "active") throw new RosterError("state");
  if (p.role === "owner" || role === "owner") throw new RosterError("owner");
  if (
    role === "staff" &&
    p.role !== "staff" &&
    r.people.filter((x) => x.role === "staff" && x.status === "active")
      .length >= STAFF_LIMIT
  )
    throw new RosterError("staff");
  return log(
    { ...r, people: r.people.map((x) => (x.id === id ? { ...x, role } : x)) },
    { action: "role", personId: id, detail: `${p.role} → ${role}` },
    at,
  );
}

export function setSuspended(
  r: Roster,
  id: string,
  suspended: boolean,
  at: string,
): Roster {
  const p = r.people.find((x) => x.id === id);
  if (!p || p.role === "owner") throw new RosterError("owner");
  if (suspended ? p.status !== "active" : p.status !== "suspended")
    throw new RosterError("state");
  if (!suspended && seatsUsed(r) >= SEAT_LIMIT) throw new RosterError("seats");
  return log(
    {
      ...r,
      people: r.people.map((x) =>
        x.id === id ? { ...x, status: suspended ? "suspended" : "active" } : x,
      ),
    },
    {
      action: suspended ? "suspend" : "unsuspend",
      personId: id,
      detail: p.name,
    },
    at,
  );
}

/** One step: alumni status, no internal sign-in, no announcement email, seat freed. */
export function graduate(r: Roster, id: string, at: string): Roster {
  const p = r.people.find((x) => x.id === id);
  if (!p || p.role === "owner") throw new RosterError("owner");
  if (p.status === "alumni") throw new RosterError("state");
  return log(
    {
      ...r,
      people: r.people.map((x) =>
        x.id === id
          ? { ...x, status: "alumni", role: "member", announcementEmail: false }
          : x,
      ),
    },
    { action: "graduate", personId: id, detail: p.name },
    at,
  );
}

export function seedRoster(
  names: { id: string; name: string }[],
  ownerName: string,
): Roster {
  return {
    people: [
      {
        id: "owner",
        name: ownerName,
        email: "",
        role: "owner",
        status: "active",
        announcementEmail: true,
      },
      ...names.map((n) => ({
        id: n.id,
        name: n.name,
        email: "",
        role: "member" as const,
        status: "active" as const,
        announcementEmail: true,
      })),
    ],
    audit: [],
  };
}

export function loadRoster(
  fallback: () => Roster,
  storage: Storage = localStorage,
): Roster {
  try {
    const raw = storage.getItem(ROSTER_KEY);
    const parsed = raw ? (JSON.parse(raw) as Roster) : null;
    return parsed && Array.isArray(parsed.people) && Array.isArray(parsed.audit)
      ? parsed
      : fallback();
  } catch {
    return fallback();
  }
}

export function saveRoster(
  r: Roster,
  storage: Storage = localStorage,
): boolean {
  try {
    storage.setItem(ROSTER_KEY, JSON.stringify(r));
    return true;
  } catch {
    return false;
  }
}

/** Where the senior member's backend will plug in. Not connected yet. */
export type RosterConnector = {
  connected: boolean;
  load?: () => Promise<Roster>;
  apply?: (next: Roster) => Promise<void>;
};
export const rosterConnector: RosterConnector = { connected: false };
