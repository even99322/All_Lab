"""Research EXP for the current pet.

Levels: Lv.50 needs TOTAL_EXP (100,000); the curve is exp_for_level().

Sources (raw points, before the daily soft cap):
  daily 3 · measurement (first open of a file) 10 · export 10 · operation 15 · analysis 20 · debackground 20
  fit (1.1.0): a finished fit, half of a measurement on a curve by traces fitted:
      E(n) = 5 + 15·ln(1 + n/10)/ln(1 + 200/10), n = traces fitted (capped at 200) — 5 … 20, never above a
      measurement. Single, continuous and global fits, EP and topic analyses; the same fit pays once a day.
  measurement_done: a measurement Lab Control just finished. E(t) = 10 + 30·ln(1 + t/10 min)/ln(1 + 12 h/10 min),
      t = measuring time without pauses (capped at 12 h), × completed fraction × share
      (share: 1.0 local; remote = initiator 0.8, measuring computer 0.2). One measurement counts once,
      however many files it wrote, and replaces the "first open" 10 for those files.
Consecutive days with the program opened: +2 % per 10-day block (applied to the raw points).

Daily soft cap: today's EXP = DAILY_CAP · (1 − e^(−raw_today / SOFT_SCALE)). DAILY_CAP = TOTAL_EXP / 15 is never
reached, so even unlimited activity needs more than 15 days to Lv.50. SOFT_SCALE is set so that an ordinary day
(20 measurements of 30 min, 10 exports, 10 operator analyses, 2 external analyses, 2 de-backgrounds ≈ 727 raw)
yields TOTAL_EXP / 240 per day: about 8 calendar months used every day (about 11 months on working days only).

Anti-farm: every award has an identity key; the same key never pays twice (re-opening the same
measurement, repeating the same export of the same file on the same day, ...). Pet clicks, drags and
animations give 0 EXP. Results do not matter: a poor fit is still research activity.
"""

from __future__ import annotations

import hashlib
import math
import time

from app.pet import registry

BASE = 10                   # basic data analysis: a measurement opened for the first time
TOTAL_EXP = 100_000
STREAK_BLOCK_DAYS = 10
STREAK_BONUS_PER_BLOCK = 0.02
WEIGHTS = {
    "daily": 3,                         # the program opened today (less than basic analysis)
    "measurement": BASE,                # basic data analysis (per file identity)
    "export": BASE,                     # data exported (per file + day)
    "operation": int(BASE * 1.5),       # operator-type analysis: transforms, formula, marks, zoom (per file)
    "analysis": int(BASE * 2.0),        # external analysis: YIG fitting ... (per file + kind + day)
    "debackground": int(BASE * 2.0),    # de-background result (per output file)
}
FASTEST_DAYS = 15                                    # even unlimited activity needs more than this
TYPICAL_DAYS = 240                                   # an ordinary research day, every day: about 8 months
TYPICAL_RAW_DAY = 727                                # see the module docstring
DAILY_CAP = TOTAL_EXP / FASTEST_DAYS
SOFT_SCALE = -TYPICAL_RAW_DAY / math.log(1 - (TOTAL_EXP / TYPICAL_DAYS) / DAILY_CAP)
DONE_BASE, DONE_EXTRA, DONE_TAU_MIN, DONE_CAP_MIN = 10.0, 30.0, 10.0, 720.0
# 1.1.0 (user, 2026-12-09): a finished fit pays half of a measurement on the same kind of curve, by the number of
# traces fitted: 5 (one trace) … 20 (200 traces or more) — never more than a measurement (10 … 40).
FIT_BASE, FIT_EXTRA, FIT_TAU_TRACES, FIT_CAP_TRACES = DONE_BASE / 2, DONE_EXTRA / 2, 10.0, 200.0
MILESTONES = (1, 10, 20, 30, 40, 50)
CAPACITY = {1: (5, 2), 10: (10, 3), 20: (20, 4), 30: (30, 5), 40: (40, 6), 50: (50, 8)}   # (backpack, quick actions)
_SEEN_LIMIT = 50_000


def exp_for_level(level: int) -> int:
    level = max(1, min(registry.MAX_LEVEL, int(level)))
    return int(round(TOTAL_EXP * ((level - 1) / (registry.MAX_LEVEL - 1)) ** 1.5))


def level_for_exp(exp: int) -> int:
    level = 1
    while level < registry.MAX_LEVEL and exp >= exp_for_level(level + 1):
        level += 1
    return level


def milestone(level: int) -> int:
    """Highest look / feature milestone (1, 10, ... 50) reached at ``level``."""
    return max(m for m in MILESTONES if m <= level)


def capacity(level: int) -> tuple[int, int]:
    return CAPACITY[milestone(level)]


def identity(kind: str, key: str, per_day: bool = False) -> str:
    raw = f"{kind}|{key}|{time.strftime('%Y-%m-%d') if per_day else ''}"
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:20]


def streak_multiplier(streak_days: int) -> float:
    return 1.0 + STREAK_BONUS_PER_BLOCK * (max(0, int(streak_days)) // STREAK_BLOCK_DAYS)


def note_open_day(state: dict, today: str | None = None) -> bool:
    """Update the consecutive-day streak; True the first time the program opens on ``today``."""
    import datetime as _dt

    today = today or time.strftime("%Y-%m-%d")
    last = state.get("last_open_day")
    if last == today:
        return False
    streak = int(state.get("streak", 0))
    try:
        gap = (_dt.date.fromisoformat(today) - _dt.date.fromisoformat(last)).days if last else None
    except ValueError:
        gap = None
    state["streak"] = streak + 1 if gap == 1 else 1
    state["last_open_day"] = today
    return True


def daily_total(raw: float) -> float:
    """EXP actually earned for ``raw`` points in one day (soft cap, never reaches DAILY_CAP)."""
    return DAILY_CAP * (1.0 - math.exp(-max(0.0, raw) / SOFT_SCALE))


def measurement_exp(minutes: float, fraction: float = 1.0) -> float:
    """Raw points for one finished measurement of ``minutes`` (pauses excluded), × completed fraction."""
    t = min(max(0.0, float(minutes or 0.0)), DONE_CAP_MIN)
    e = DONE_BASE + DONE_EXTRA * math.log1p(t / DONE_TAU_MIN) / math.log1p(DONE_CAP_MIN / DONE_TAU_MIN)
    return e * min(1.0, max(0.0, float(fraction if fraction is not None else 1.0)))


def _pay(state: dict, raw_gain: float, today: str | None = None) -> int:
    """Add raw points to today's tally and pay the soft-capped difference to the current pet."""
    pet = state["current"]
    today = today or time.strftime("%Y-%m-%d")
    day = state.get("today") if isinstance(state.get("today"), dict) else {}
    if day.get("date") != today:
        day = {"date": today, "raw": 0.0, "paid": 0}
    day["raw"] = float(day.get("raw", 0.0)) + raw_gain
    target = int(round(daily_total(day["raw"])))
    gain = max(0, target - int(day.get("paid", 0)))
    day["paid"] = int(day.get("paid", 0)) + gain
    state["today"] = day
    exp = state.setdefault("exp", {})
    exp[pet] = int(exp.get(pet, 0)) + gain
    state["levels"][pet] = level_for_exp(exp[pet])
    return gain


def _consume(state: dict, ident: str) -> bool:
    """True the first time ``ident`` is seen (and remembers it)."""
    seen = state.setdefault("seen", [])
    if ident in seen:
        return False
    seen.append(ident)
    if len(seen) > _SEEN_LIMIT:
        del seen[: len(seen) - _SEEN_LIMIT]
    return True


def award(state: dict, kind: str, key: str, *, per_day: bool = False) -> int:
    """Add EXP for one research event to the current pet.

    Returns the EXP paid (may be 0 near the daily soft cap), or -1 when nothing was recorded
    (duplicate event, unknown kind or no pet)."""
    pet = state.get("current")
    if pet is None or kind not in WEIGHTS or not key:
        return -1
    if not _consume(state, identity(kind, key, per_day)):
        return -1
    raw = WEIGHTS[kind] * streak_multiplier(state.get("streak", 0))
    return _pay(state, max(1.0, raw))


def fit_exp(traces: int) -> float:
    """Raw points for one finished fit of ``traces`` traces (single fit 1, continuous fit = its slices …)."""
    n = min(max(1.0, float(traces or 1)), FIT_CAP_TRACES)
    return FIT_BASE + FIT_EXTRA * math.log1p(n / FIT_TAU_TRACES) / math.log1p(FIT_CAP_TRACES / FIT_TAU_TRACES)


def award_fit(state: dict, key: str, traces: int) -> int:
    """A finished fit (same return values as award()); the same ``key`` pays once a day."""
    pet = state.get("current")
    if pet is None or not key:
        return -1
    if not _consume(state, identity("fit", key, True)):
        return -1
    raw = fit_exp(traces) * streak_multiplier(state.get("streak", 0))
    return _pay(state, raw)


def award_measurement(state: dict, run_key: str, minutes: float, fraction: float = 1.0, share: float = 1.0,
                      paths=()) -> int:
    """A measurement Lab Control just finished (same return values as award()).

    One run counts once however many files it wrote; those files' "first open" award is consumed here so
    opening them right after pays nothing more."""
    pet = state.get("current")
    if pet is None or not run_key:
        return -1
    if not _consume(state, identity("measurement_done", run_key)):
        return -1
    for p in paths or ():
        _consume(state, identity("measurement", str(p)))
    share = min(1.0, max(0.0, float(share if share is not None else 1.0)))
    raw = measurement_exp(minutes, fraction) * share * streak_multiplier(state.get("streak", 0))
    return _pay(state, raw)
