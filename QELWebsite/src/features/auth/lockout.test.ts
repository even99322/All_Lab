import { afterEach, describe, expect, it } from "vitest";
import {
  LOCK_KEY,
  MAX_COOLDOWN_MS,
  attemptsLeft,
  cooldownFor,
  formatCountdown,
  freshLock,
  isLocked,
  loadLock,
  recordFailure,
  remainingMs,
  saveLock,
} from "./lockout";

afterEach(() => localStorage.clear());

describe("device sign-in cool-down", () => {
  it("locks on the fifth consecutive failure for 30 seconds", () => {
    let s = freshLock();
    for (let i = 0; i < 4; i++) s = recordFailure(s, 1000);
    expect(isLocked(s, 1000)).toBe(false);
    expect(attemptsLeft(s)).toBe(1);
    s = recordFailure(s, 1000);
    expect(isLocked(s, 1000)).toBe(true);
    expect(remainingMs(s, 1000)).toBe(30_000);
    expect(isLocked(s, 31_000)).toBe(false);
  });

  it("doubles each cool-down and caps it at one hour", () => {
    expect([0, 1, 2, 3, 4, 5, 6, 7, 8].map(cooldownFor)).toEqual([
      30_000, 60_000, 120_000, 240_000, 480_000, 960_000, 1_920_000, 3_600_000,
      3_600_000,
    ]);
    let s = freshLock();
    let now = 0;
    for (let lock = 0; lock < 3; lock++) {
      for (let i = 0; i < 5; i++) s = recordFailure(s, now);
      now = s.lockedUntil;
    }
    expect(s.strikes).toBe(3);
    expect(cooldownFor(99)).toBe(MAX_COOLDOWN_MS);
  });

  it("ignores attempts during a cool-down", () => {
    let s = freshLock();
    for (let i = 0; i < 5; i++) s = recordFailure(s, 0);
    expect(recordFailure(s, 10)).toBe(s);
  });

  it("persists per device and survives broken storage", () => {
    let s = freshLock();
    for (let i = 0; i < 5; i++) s = recordFailure(s, 0);
    saveLock(s);
    expect(loadLock()).toEqual(s);
    saveLock(freshLock());
    expect(localStorage.getItem(LOCK_KEY)).toBeNull();
    localStorage.setItem(LOCK_KEY, '{"failures":9}');
    expect(loadLock()).toEqual(freshLock());
  });

  it("formats the countdown", () => {
    expect(formatCountdown(30_000)).toBe("00:30");
    expect(formatCountdown(61_500)).toBe("01:02");
    expect(formatCountdown(3_600_000)).toBe("1:00:00");
  });
});
