import { cleanup, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/render";
import { hubAuth } from "./authConnector";
import {
  refreshSession,
  resetSessionForTests,
  safeNext,
  sessionState,
  signOut,
} from "./session";

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const alice = { username: "alice", display_name: "Alice", owner: false };

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  resetSessionForTests();
  window.localStorage.clear();
});

describe("lab account session through the NAS website gateway", () => {
  it("knows signed-in, signed-out and no-backend states", async () => {
    expect(
      (
        await refreshSession((() =>
          json({ ok: true, user: alice })) as typeof fetch)
      ).status,
    ).toBe("signed-in");
    expect(sessionState().user?.username).toBe("alice");
    expect(
      (await refreshSession((() => json({ ok: false }, 401)) as typeof fetch))
        .status,
    ).toBe("signed-out");
    expect(
      (
        await refreshSession((() =>
          Promise.reject(new Error("offline"))) as typeof fetch)
      ).status,
    ).toBe("unavailable");
    expect(
      (await refreshSession((() => json({}, 502)) as typeof fetch)).status,
    ).toBe("unavailable");
  });
  it("signs in with the lab account and maps the gateway's reasons", async () => {
    const calls: [string, RequestInit][] = [];
    vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
      calls.push([url, init]);
      return json({ ok: true, user: alice });
    });
    expect(await hubAuth.signIn("alice", "pw")).toEqual({
      ok: true,
      user: alice,
    });
    expect(calls[0]![0]).toBe("/api/web/login");
    expect(JSON.parse(String(calls[0]![1].body))).toEqual({
      username: "alice",
      password: "pw",
    });
    expect(sessionState().status).toBe("signed-in");
    for (const [status, reason, expected] of [
      [401, "invalid", "invalid"],
      [429, "locked", "locked"],
      [403, "not-allowed", "not-allowed"],
      [502, "unavailable", "unavailable"],
      [500, "weird", "unavailable"],
    ] as const) {
      vi.stubGlobal("fetch", () => json({ ok: false, reason }, status));
      expect(await hubAuth.signIn("alice", "x")).toEqual({
        ok: false,
        reason: expected,
      });
    }
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    expect(await hubAuth.signIn("alice", "x")).toEqual({
      ok: false,
      reason: "unavailable",
    });
    expect(hubAuth.methods.google).toBe(false);
  });
  it("signs out through the gateway", async () => {
    const urls: string[] = [];
    await signOut(((url: string) => {
      urls.push(url);
      return json({ ok: true });
    }) as typeof fetch);
    expect(urls).toEqual(["/api/web/logout"]);
    expect(sessionState().status).toBe("signed-out");
  });
  it("follows only same-site paths after signing in", () => {
    expect(safeNext("/workspace/academy")).toBe("/workspace/academy");
    expect(safeNext("/api/web/library/0123456789abcdef")).toBe(
      "/api/web/library/0123456789abcdef",
    );
    for (const bad of [
      null,
      "",
      "https://evil.example",
      "//evil.example",
      "/\\evil",
    ])
      expect(safeNext(bad)).toBeNull();
  });
});

describe("workspace lock", () => {
  it("sends signed-out visitors to the sign-in page and back afterwards", async () => {
    let signedIn = false;
    vi.stubGlobal("fetch", (url: string) => {
      if (url === "/api/web/me")
        return signedIn
          ? json({ ok: true, user: alice })
          : json({ ok: false }, 401);
      if (url === "/api/web/login") {
        signedIn = true;
        return json({ ok: true, user: alice });
      }
      return json({}, 404);
    });
    const user = userEvent.setup();
    renderAt("/workspace/academy");
    expect(
      await screen.findByRole("heading", { name: "登入實驗室工作區" }),
    ).toBeVisible();
    await user.type(screen.getByLabelText("帳號或 Email"), "alice");
    await user.type(screen.getByLabelText("密碼"), "pw");
    await user.click(screen.getByRole("button", { name: "登入" }));
    await waitFor(() => expect(sessionState().status).toBe("signed-in"));
    await waitFor(() =>
      expect(document.querySelector(".workspace-shell")).not.toBeNull(),
    );
  });
  it("stays open when no account backend answers (local preview)", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new Error("no backend")));
    renderAt("/workspace");
    await waitFor(() => expect(sessionState().status).toBe("unavailable"));
    expect(document.querySelector(".workspace-shell")).not.toBeNull();
  });
});
