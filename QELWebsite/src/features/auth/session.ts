import { useEffect, useState } from "react";

/**
 * Lab account session, served by the NAS website gateway (qel-web):
 * `GET /api/web/me`, `POST /api/web/login`, `POST /api/web/logout`.
 * Accounts are the lab's existing paper-library accounts; this site never
 * stores or checks passwords itself.
 */
export type SiteRole = "owner" | "staff" | "member" | "alumni";
export type SessionUser = {
  username: string;
  display_name: string;
  owner: boolean;
  /** Website role from the NAS member list (qel-web); absent on older gateways. */
  role?: SiteRole;
  /** The member card this account edits, if any. */
  card?: string | null;
};

/** Staff tools: the Hub owner and the (at most two) staff seats. */
export function isStaff(user: SessionUser | null | undefined): boolean {
  return (
    !!user && (user.owner || user.role === "owner" || user.role === "staff")
  );
}
export type SessionState =
  | { status: "loading"; user: null }
  | { status: "signed-in"; user: SessionUser }
  | { status: "signed-out"; user: null }
  /** No account backend answered (local preview or static hosting). */
  | { status: "unavailable"; user: null };

type Listener = (s: SessionState) => void;
let state: SessionState = { status: "loading", user: null };
let pending: Promise<SessionState> | null = null;
const listeners = new Set<Listener>();

function set(next: SessionState) {
  state = next;
  for (const l of listeners) l(state);
}

export function sessionState(): SessionState {
  return state;
}

export async function refreshSession(
  fetchImpl: typeof fetch = fetch,
): Promise<SessionState> {
  if (pending) return pending;
  pending = (async () => {
    try {
      const r = await fetchImpl("/api/web/me", {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      const d = (await r.json().catch(() => null)) as {
        user?: SessionUser | null;
      } | null;
      if (r.ok && d?.user?.username) set({ status: "signed-in", user: d.user });
      else if (r.status === 401) set({ status: "signed-out", user: null });
      else set({ status: "unavailable", user: null });
    } catch {
      set({ status: "unavailable", user: null });
    } finally {
      pending = null;
    }
    return state;
  })();
  return pending;
}

export function setSignedIn(user: SessionUser) {
  set({ status: "signed-in", user });
}

/** Re-read the account (e.g. after the first profile save created a card). */
export async function reloadSession(fetchImpl: typeof fetch = fetch) {
  pending = null;
  return refreshSession(fetchImpl);
}

export async function signOut(fetchImpl: typeof fetch = fetch) {
  try {
    await fetchImpl("/api/web/logout", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
  } catch {
    // The cookie is cleared by the gateway; offline sign-out still forgets locally.
  }
  set({ status: "signed-out", user: null });
}

/** React view of the session; checks the gateway once per page load. */
export function useSession(): SessionState {
  const [s, setS] = useState(state);
  useEffect(() => {
    listeners.add(setS);
    // Catch up with any change between render and subscription, then check once.
    if (state.status === "loading") void refreshSession();
    else queueMicrotask(() => setS(state));
    return () => {
      listeners.delete(setS);
    };
  }, []);
  return s;
}

/** Only same-site paths are followed after signing in. */
export function safeNext(next: string | null): string | null {
  if (
    !next ||
    !next.startsWith("/") ||
    next.startsWith("//") ||
    next.includes("\\")
  )
    return null;
  return next;
}

/** For tests. */
export function resetSessionForTests(
  next: SessionState = { status: "loading", user: null },
) {
  state = next;
  pending = null;
}
