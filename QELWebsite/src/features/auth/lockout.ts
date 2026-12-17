/**
 * Device-level sign-in cool-down. After MAX_FAILURES consecutive wrong
 * credentials on this browser, sign-in pauses; each further lock doubles the
 * pause (30 s, 1 min, 2 min … capped at 1 h). It is stored per device, not per
 * account, and a successful sign-in clears it.
 *
 * This is a courtesy guard in the browser. Real brute-force protection must
 * also be enforced by the account backend, which can answer "locked".
 */
export const LOCK_KEY = "qel-login-guard-v1";
export const MAX_FAILURES = 5;
export const FIRST_COOLDOWN_MS = 30_000;
export const MAX_COOLDOWN_MS = 3_600_000;

export interface LockState {
  /** consecutive wrong attempts since the last lock or success */
  failures: number;
  /** how many cool-downs this device has already served */
  strikes: number;
  /** epoch ms when the current cool-down ends, or 0 */
  lockedUntil: number;
}

export const freshLock = (): LockState => ({
  failures: 0,
  strikes: 0,
  lockedUntil: 0,
});

export function cooldownFor(strike: number): number {
  return Math.min(FIRST_COOLDOWN_MS * 2 ** strike, MAX_COOLDOWN_MS);
}

export function isLocked(state: LockState, now: number): boolean {
  return state.lockedUntil > now;
}

export function remainingMs(state: LockState, now: number): number {
  return Math.max(0, state.lockedUntil - now);
}

/** Count one wrong attempt; the fifth starts the next cool-down. */
export function recordFailure(state: LockState, now: number): LockState {
  if (isLocked(state, now)) return state;
  const failures = state.failures + 1;
  if (failures < MAX_FAILURES) return { ...state, failures };
  return {
    failures: 0,
    strikes: state.strikes + 1,
    lockedUntil: now + cooldownFor(state.strikes),
  };
}

export function attemptsLeft(state: LockState): number {
  return MAX_FAILURES - state.failures;
}

function isLockState(value: unknown): value is LockState {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    Number.isInteger(v.failures) &&
    Number.isInteger(v.strikes) &&
    typeof v.lockedUntil === "number" &&
    (v.failures as number) >= 0 &&
    (v.failures as number) < MAX_FAILURES &&
    (v.strikes as number) >= 0
  );
}

export function loadLock(storage: Storage = localStorage): LockState {
  try {
    const parsed: unknown = JSON.parse(storage.getItem(LOCK_KEY) ?? "null");
    return isLockState(parsed) ? parsed : freshLock();
  } catch {
    return freshLock();
  }
}

export function saveLock(state: LockState, storage: Storage = localStorage) {
  try {
    if (state.failures === 0 && state.strikes === 0 && !state.lockedUntil)
      storage.removeItem(LOCK_KEY);
    else storage.setItem(LOCK_KEY, JSON.stringify(state));
  } catch {
    // storage unavailable: the guard simply resets with the page
  }
}

/** mm:ss, or h:mm:ss for the one-hour cap */
export function formatCountdown(ms: number): string {
  const total = Math.ceil(ms / 1000);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}
