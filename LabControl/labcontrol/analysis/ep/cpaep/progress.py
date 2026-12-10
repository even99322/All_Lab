# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/cpaep/progress.py 複製，請勿直接修改。
"""Nested progress reporting: every stage maps its own 0–1 onto a slice of the whole run.

A callback receives ``(message, fraction)``: ``message`` is a short text (or
None when only the fraction moved) and ``fraction`` the overall 0–1 progress.
"""

from __future__ import annotations

import inspect
from contextlib import contextmanager
from contextvars import ContextVar


class AnalysisCancelled(Exception):
    """The owner of the current analysis requested a stop."""


_cancel_check = ContextVar("ep_cancel_check", default=None)


@contextmanager
def cancellation_scope(cancel_check):
    token = _cancel_check.set(cancel_check)
    try:
        checkpoint()
        yield
        checkpoint()
    finally:
        _cancel_check.reset(token)


def checkpoint():
    check = _cancel_check.get()
    if check is not None and check():
        raise AnalysisCancelled


class Progress:
    def __init__(self, callback=None, lo: float = 0.0, hi: float = 1.0):
        self._cb = callback
        self.lo, self.hi = lo, hi

    def __call__(self, message: str | None = None, fraction: float = 0.0):
        checkpoint()
        if self._cb is None:
            return
        fraction = min(max(float(fraction), 0.0), 1.0)
        self._cb(message, self.lo + (self.hi - self.lo) * fraction)

    def sub(self, a: float, b: float) -> "Progress":
        span = self.hi - self.lo
        return Progress(self._cb, self.lo + span * a, self.lo + span * b)

    def done(self, message: str | None = None):
        self(message, 1.0)


def as_progress(progress) -> Progress:
    """Accept None, a Progress, a ``f(message)`` or a ``f(message, fraction)`` callable."""
    if isinstance(progress, Progress):
        return progress
    if progress is None:
        return Progress()
    try:
        takes_two = len(inspect.signature(progress).parameters) >= 2
    except (TypeError, ValueError):
        takes_two = False
    if takes_two:
        return Progress(progress)
    return Progress(lambda message, _fraction: message is not None and progress(message))
