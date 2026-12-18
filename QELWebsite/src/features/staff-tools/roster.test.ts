import { describe, expect, it } from "vitest";
import {
  RosterError,
  SEAT_LIMIT,
  addPerson,
  graduate,
  seatsUsed,
  seedRoster,
  setAccount,
  setRole,
  setSuspended,
} from "./roster";

const T = "2026-12-12T00:00:00.000Z";
const code = (fn: () => unknown) => {
  try {
    fn();
  } catch (e) {
    return (e as RosterError).code;
  }
  return "ok";
};
const base = () => seedRoster([{ id: "m1", name: "A" }], "PI");

describe("members & allowlist rules (preview)", () => {
  it("adds by email with a role and rejects bad or duplicate emails", () => {
    let r = addPerson(
      base(),
      { name: "B", email: " B@Lab.edu ", role: "member" },
      T,
      "m2",
    );
    expect(r.people.at(-1)).toMatchObject({
      email: "b@lab.edu",
      status: "active",
      announcementEmail: true,
    });
    expect(
      code(() =>
        addPerson(r, { name: "C", email: "nope", role: "member" }, T, "m3"),
      ),
    ).toBe("email");
    expect(
      code(() =>
        addPerson(
          r,
          { name: "C", email: "b@lab.edu", role: "member" },
          T,
          "m3",
        ),
      ),
    ).toBe("duplicate");
    expect(r.audit[0]?.action).toBe("add");
    r = setRole(r, "m2", "staff", T);
    expect(r.people.find((p) => p.id === "m2")?.role).toBe("staff");
  });

  it("enforces 30 seats and two staff seats; the permanent administrator is fixed", () => {
    let r = base();
    for (let i = 0; seatsUsed(r) < SEAT_LIMIT; i++)
      r = addPerson(
        r,
        { name: `x${i}`, email: `x${i}@lab.edu`, role: "member" },
        T,
        `x${i}`,
      );
    expect(
      code(() =>
        addPerson(r, { name: "z", email: "z@lab.edu", role: "member" }, T, "z"),
      ),
    ).toBe("seats");
    r = setRole(setRole(r, "x0", "staff", T), "x1", "staff", T);
    expect(code(() => setRole(r, "x2", "staff", T))).toBe("staff");
    expect(code(() => setRole(r, "owner", "member", T))).toBe("owner");
    expect(code(() => setSuspended(r, "owner", true, T))).toBe("owner");
  });

  it("graduation frees the seat, stops announcement email and keeps the person on record", () => {
    const r = base();
    const before = seatsUsed(r);
    const g = graduate(r, "m1", T);
    const p = g.people.find((x) => x.id === "m1")!;
    expect(p).toMatchObject({ status: "alumni", announcementEmail: false });
    expect(seatsUsed(g)).toBe(before - 1);
    expect(g.audit[0]).toMatchObject({ action: "graduate", personId: "m1" });
    expect(code(() => graduate(g, "m1", T))).toBe("state");
  });

  it("suspension can be lifted while a seat is free", () => {
    const s = setSuspended(base(), "m1", true, T);
    expect(s.people.find((x) => x.id === "m1")?.status).toBe("suspended");
    expect(
      setSuspended(s, "m1", false, T).people.find((x) => x.id === "m1")?.status,
    ).toBe("active");
  });
  it("links lab accounts and adds people by account alone", () => {
    let r = base();
    r = addPerson(
      r,
      { name: "B", email: "", account: "bob", role: "member" },
      T,
      "m2",
    );
    expect(r.people.find((p) => p.id === "m2")!.account).toBe("bob");
    expect(
      code(() =>
        addPerson(
          r,
          { name: "C", email: "", account: "BOB", role: "member" },
          T,
          "m3",
        ),
      ),
    ).toBe("duplicate");
    expect(
      code(() =>
        addPerson(r, { name: "D", email: "", role: "member" }, T, "m4"),
      ),
    ).toBe("email");
    expect(code(() => setAccount(r, "m1", "has space", T))).toBe("account");
    expect(code(() => setAccount(r, "m1", "bob", T))).toBe("duplicate");
    r = setAccount(r, "m1", "alice", T);
    expect(r.people.find((p) => p.id === "m1")!.account).toBe("alice");
    expect(r.audit[0]!.action).toBe("account");
  });
});
