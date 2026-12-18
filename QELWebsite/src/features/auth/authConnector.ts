import { setSignedIn, type SessionUser } from "./session";

/**
 * The only seam between the sign-in screens and the account backend, which
 * another lab member builds (allowlist, passwords, sessions). This site never
 * stores or checks passwords itself. Until that backend is plugged in, every
 * attempt reports "unavailable".
 */
export type SignInResult =
  | { ok: true; user?: SessionUser }
  | {
      ok: false;
      reason: "invalid" | "not-allowed" | "locked" | "unavailable";
    };

export interface AuthConnector {
  /** Which sign-in methods to show; the backend owner decides. */
  readonly methods: { password: boolean; google: boolean };
  signIn(account: string, password: string): Promise<SignInResult>;
  signInWithGoogle(): Promise<SignInResult>;
}

export const pendingAuth: AuthConnector = {
  methods: { password: true, google: true },
  signIn: async () => ({ ok: false, reason: "unavailable" }),
  signInWithGoogle: async () => ({ ok: false, reason: "unavailable" }),
};

/**
 * Lab accounts through the NAS website gateway (qel-web → Hub → paper library).
 * The gateway sets an HttpOnly session cookie; no token reaches this code.
 */
export const hubAuth: AuthConnector = {
  methods: { password: true, google: false },
  async signIn(account, password) {
    try {
      const r = await fetch("/api/web/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: account, password }),
      });
      const d = (await r.json().catch(() => ({}))) as {
        ok?: boolean;
        reason?: string;
        user?: SessionUser;
      };
      if (r.ok && d.ok && d.user) {
        setSignedIn(d.user);
        return { ok: true, user: d.user };
      }
      const reason =
        d.reason === "invalid" ||
        d.reason === "not-allowed" ||
        d.reason === "locked"
          ? d.reason
          : "unavailable";
      return { ok: false, reason };
    } catch {
      return { ok: false, reason: "unavailable" };
    }
  },
  signInWithGoogle: async () => ({ ok: false, reason: "unavailable" }),
};

/** The shared alumni account has no self-service password reset. */
export const ALUMNI_ACCOUNT = "ccuqel_alumnus";
