"""One-line hooks the rest of LabLogViewer calls when research happens. Never raises."""

from __future__ import annotations

from pathlib import Path


def research(kind: str, key, *, per_day: bool = False) -> None:
    try:
        from app.pet.manager import manager

        mgr = manager()
        if mgr is not None and key:
            key = str(key)
            prefix, sep, rest = key.rpartition("|")
            try:
                key = f"{prefix}{sep}{Path(rest).resolve()}"
            except (OSError, ValueError):
                pass
            mgr.award(kind, key, per_day)
    except Exception:
        pass


def fit_done(kind: str, source, traces: int = 1, detail: str = "") -> None:
    """A fit finished (1.1.0): pet EXP on the fit curve (progress.fit_exp). ``kind`` = single, continuous,
    global, ep, bic …; ``detail`` tells fits of the same file apart (slice, range). Never raises.

    The fitting window usually runs in the analysis process, which has no pet: there the EXP is written
    straight into state/pet.json (like a measurement finished while no pet is shown)."""
    try:
        if not source:
            return
        try:
            path = str(Path(str(source)).resolve())
        except (OSError, ValueError):
            path = str(source)
        key = f"{kind}:{detail}|{path}"
        from app.pet.manager import manager

        mgr = manager()
        if mgr is not None:
            mgr.award_fit(key, int(traces or 1))
            return
        from app.pet import journal, progress, store

        state = store.load()
        if state["current"] is not None and progress.award_fit(state, key, int(traces or 1)) >= 0:
            store.save(state)
            try:
                journal.record_research("analysis", key)
            except Exception:
                pass
    except Exception:
        pass


def measurement_done(info: dict, paths=()) -> None:
    """Lab Control finished a measurement: pay its EXP once (progress.award_measurement).

    Works with or without the pet window (single-file mode, or a headless ``--pet-exp`` start): without a
    running pet manager the EXP is written straight into state/pet.json and shows next time. Never raises."""
    try:
        from app.pet.manager import apply_measurement, manager

        mgr = manager()
        if mgr is not None:
            mgr.award_measurement(info, paths)
            return
        from app.pet import store

        state = store.load()
        if state["current"] is not None and apply_measurement(state, info, paths) >= 0:
            store.save(state)
    except Exception:
        pass
