"""Pre-select a Background while the user clicks through the Browser (1.1.0, 2026-12-11).

Nothing happens on the click itself: a short pause (``DELAY_MS``) lets quick clicking
through the list go by. Then the Backgrounds of the same folder are ranked by name and
time (no file is opened) and, on a local drive only, a worker thread confirms the best
few by their Frequency axes. Answers are remembered, so opening De-background never
waits: it takes the remembered answer, or ranks by name on the spot (microseconds).
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from app.core import background_match
from app.core.background_match import BackgroundSuggestion
from app.core.database_scanner import LogEntry

DELAY_MS = 300


class BackgroundMatcher(QObject):
    ready = Signal(object)                     # BackgroundSuggestion | None, for the selected Data
    _verified = Signal(object, object)         # (key, BackgroundSuggestion) from the worker thread

    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self._pending: LogEntry | None = None
        self._cache: dict[tuple, BackgroundSuggestion] = {}
        self._running: set[tuple] = set()
        self._token = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(DELAY_MS)
        self.timer.timeout.connect(self._work)
        self._verified.connect(self._on_verified, Qt.ConnectionType.QueuedConnection)

    # -- helpers -----------------------------------------------------------------------------------
    def _entries(self) -> list[LogEntry]:
        result = getattr(self.browser, "scan_result", None)
        return list(result.entries) if result is not None else []

    def _tags_of(self, entry: LogEntry):
        store, result = getattr(self.browser, "tag_store", None), getattr(self.browser, "scan_result", None)
        if store is None or result is None:
            return ()
        return store.tags_for(self.browser._entry_database(entry), entry.relative_path)

    def _ranked(self, entry: LogEntry) -> list[LogEntry]:
        if not background_match.is_target_candidate(entry, self._tags_of):
            return []
        return background_match.candidates(entry, self._entries(), self._tags_of)

    @staticmethod
    def _key(entry: LogEntry, ranked: list[LogEntry]) -> tuple:
        return (entry.absolute_path, entry.mtime,
                tuple((bg.absolute_path, bg.mtime) for bg in ranked[:background_match.VERIFY_LIMIT]))

    # -- the Browser asks ------------------------------------------------------------------------
    def request(self, entry: LogEntry | None) -> None:
        """The selection changed: work it out after a short pause, in the background."""
        self._token += 1
        self._pending = entry
        if entry is None or entry.status != "ok":
            self.timer.stop()
            self.ready.emit(None)
            return
        self.timer.start()

    def suggestion_for(self, entry: LogEntry | None) -> BackgroundSuggestion | None:
        """Right now, without waiting: the confirmed answer if there is one, else by name and time."""
        if entry is None or entry.status != "ok":
            return None
        ranked = self._ranked(entry)
        if not ranked:
            return None
        cached = self._cache.get(self._key(entry, ranked))
        if cached is not None:
            return cached
        return BackgroundSuggestion(entry.absolute_path, ranked[0].absolute_path, None)

    def _work(self) -> None:
        entry = self._pending
        if entry is None:
            return
        ranked = self._ranked(entry)
        if not ranked:
            self.ready.emit(None)
            return
        key = self._key(entry, ranked)
        cached = self._cache.get(key)
        if cached is not None:
            self.ready.emit(cached)
            return
        self.ready.emit(BackgroundSuggestion(entry.absolute_path, ranked[0].absolute_path, None))
        from app.core import net_cache

        if net_cache.is_network_path(entry.absolute_path) or key in self._running:
            return                              # network drive: by name and time only, nothing is opened
        self._running.add(key)
        token, paths, target = self._token, [bg.absolute_path for bg in ranked], entry.absolute_path
        signal = self._verified

        def work():
            try:
                found = background_match.verify_candidates(
                    target, paths, cancelled=lambda: self._token != token)
            except Exception:
                found = None
            try:
                signal.emit(key, found)
            except RuntimeError:
                pass                            # the window was closed meanwhile

        threading.Thread(target=work, name="llv-background-match", daemon=True).start()

    def _on_verified(self, key: tuple, found) -> None:
        self._running.discard(key)
        if found is None or found.verified is None:
            return                              # cancelled: a later click asks again
        self._cache[key] = found
        pending = self._pending
        if pending is not None and pending.absolute_path == found.target_path:
            self.ready.emit(found)
