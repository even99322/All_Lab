"""The beginner tutorial: "follow the light" — a real round of clicks on teaching data (v1.1.0).

Each step points the light wave at one thing; clicking it (doing the step) moves on. The card has Back, Skip this
step and End tutorial. This first version has the Home part; the plan (docs/future-requirements.md) adds Viewer,
3D, fitting, tools and DXF as separate parts that can be replayed on their own.

The card texts live here for now; once the document tool is in, Help and these cards share one text.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.tutorial import data
from app.tutorial.lightwave import LightWave


def language() -> str:
    try:
        from app.localization import get_localization_manager

        return "en" if str(get_localization_manager().language).lower().startswith("en") else "zh"
    except Exception:  # noqa: BLE001
        return "en"


BUTTONS = {
    "zh": {"back": "上一步", "skip": "跳過這一步", "end": "結束教學", "next": "下一步", "start": "開始",
           "finish": "完成", "step": "第 {n} / {total} 步", "loading": "正在準備教學資料⋯",
           "next_part": "下一段：{part}", "stop": "先到這裡", "all": "從頭全部", "choose": "要從哪裡開始？",
           "done_mark": "（已完成）", "cancel": "取消", "again": "想再玩一次：<b>說明 › 五分鐘上手</b>，或 "
           "<b>設定 › 關於</b> 裡的「新手教學」。"},
    "en": {"back": "Back", "skip": "Skip this step", "end": "End tutorial", "next": "Next", "start": "Start",
           "finish": "Done", "step": "Step {n} of {total}", "loading": "Preparing the teaching data…",
           "next_part": "Next: {part}", "stop": "Stop here", "all": "Everything from the start",
           "choose": "Where would you like to start?", "done_mark": " (done)", "cancel": "Cancel",
           "again": "To play it again: <b>Help › Five-minute start</b>, or “Beginner Tutorial” in <b>Settings › "
           "About</b>."},
}

PART_ORDER = ("home", "viewer", "fitting", "three_d")
PARTS = {"home": {"zh": "首頁", "en": "Home"}, "viewer": {"zh": "Viewer", "en": "Viewer"},
         "fitting": {"zh": "擬合", "en": "Fitting"}, "three_d": {"zh": "3D", "en": "3D"}}


# Buttons named in the cards, written as the interface shows them (its own language, not the tutorial's).
UI_NAMES = {"select": "Select…", "generate": "Generate", "open_viewer": "Open in Viewer", "ok": "OK",
            "tags_menu": "Tags", "manage_tags": "Manage Tags...", "view_all": "View All",
            "show_individual": "Show individual", "enable_eq": "Equations: Off", "disable_eq": "Equations: On", "save": "Save",
            "auto_guess": "Auto Guess", "start_fit": "Start Fit", "start_batch": "Start Continuous Fit",
            "model_library": "Model Library...", "copy_report": "Copy Fit Report",
            "report": "Export Summary Report…", "single_fit": "Single Fit", "continuous": "Continuous Fit",
            "phase_node": "Phase / Node", "global_fit": "Global Linked Fit", "topic": "Topic Analysis",
            "auto": "Auto"}


def ui_names() -> dict:
    try:
        from app.localization.manager import translate_for_display

        return {key: translate_for_display(text) for key, text in UI_NAMES.items()}
    except Exception:  # noqa: BLE001
        return dict(UI_NAMES)


def fill(text: str) -> str:
    for key, name in ui_names().items():
        text = text.replace("{" + key + "}", name)
    return text


@dataclass
class Step:
    key: str
    zh: tuple[str, str]                          # (title, text)
    en: tuple[str, str]
    target: Callable[[], QWidget | None] | None = None
    done: Callable[[], bool] | None = None       # checked repeatedly: True → the step is done, go on
    skip: Callable[[], None] | None = None       # what "Skip this step" does for the user
    button: str = ""                             # "next" / "start" / "part_done": a card button instead of a target
    part: str = ""                               # set when the part's steps are put together
    remote: str = ""                             # a block played in the analysis process when the window is there
    alive: Callable[[], bool] | None = None      # False → the step cannot go on (its window closed) …
    fallback: str = ""                           # … and the tutorial goes back to this step

    def text(self, lang: str) -> tuple[str, str]:
        return self.en if lang == "en" else self.zh


def _scroll_into_view(target: QWidget) -> None:
    """A target inside a scroll area (e.g. the Viewer's settings) is scrolled to where it can be seen."""
    from PySide6.QtWidgets import QScrollArea

    parent = target.parentWidget()
    while parent is not None:
        if isinstance(parent, QScrollArea):
            parent.ensureWidgetVisible(target, 20, 30)
        parent = parent.parentWidget()


def _card_follows(card: QWidget, window: QWidget) -> None:
    """1.1.2 Windows: the card is a small window owned by the home window, and on Windows raising an owned window
    brings its owner up with it. Raising the card put the home window over the Viewer the steps were about (the
    Viewer and its light hidden behind it). On Windows the card is owned by the window the light is on instead."""
    if sys.platform != "win32":
        return
    try:
        card.winId()
        own, owner = card.windowHandle(), window.window().windowHandle()
        if own is None or owner is None or own.transientParent() is owner:
            return
        shown = card.isVisible()
        if shown:
            card.hide()
        own.setTransientParent(owner)
        if shown:
            card.show()
    except RuntimeError:
        pass


class Card(QFrame):
    """The card beside the target: what to do, and Back / Skip this step / End tutorial."""

    def __init__(self, window: QWidget):
        # a small window of its own (owned by the home window), so the light never lies over it
        super().__init__(window, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("tutorialCard")
        self.setFixedWidth(340)
        self.setStyleSheet(
            "QFrame#tutorialCard { background: palette(window); border: 1px solid palette(mid);"
            " border-radius: 14px; }"
            "QLabel#tutorialCardStep { color: palette(placeholder-text); font-size: 11px; }"
            "QLabel#tutorialCardTitle { font-size: 16px; font-weight: 600; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        self.step_label = QLabel()
        self.step_label.setObjectName("tutorialCardStep")
        self.title = QLabel()
        self.title.setObjectName("tutorialCardTitle")
        self.title.setWordWrap(True)
        self.body = QLabel()
        self.body.setObjectName("tutorialCardBody")
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.TextFormat.RichText)
        for widget in (self.step_label, self.title, self.body):
            layout.addWidget(widget)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.back_button = QPushButton()
        self.back_button.setObjectName("tutorialBack")
        self.skip_button = QPushButton()
        self.skip_button.setObjectName("tutorialSkip")
        self.end_button = QPushButton()
        self.end_button.setObjectName("tutorialEnd")
        self.go_button = QPushButton()
        self.go_button.setObjectName("tutorialGo")
        row.addWidget(self.back_button)
        row.addWidget(self.skip_button)
        row.addStretch(1)
        row.addWidget(self.end_button)
        row.addWidget(self.go_button)
        layout.addLayout(row)
        from app.localization.manager import keep_language

        keep_language(self)                      # the tutorial's language, whatever the interface's

    def resizeEvent(self, event):  # noqa: N802 - Qt API spelling
        super().resizeEvent(event)
        if self.isWindow():                       # a floating card: rounded like the one inside the window
            from PySide6.QtGui import QPainterPath, QRegion

            path = QPainterPath()
            path.addRoundedRect(self.rect(), 14, 14)
            self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        else:
            self.clearMask()

    def place_beside(self, hole: QRect) -> None:
        """Right of the target when there is room, else left, below, above; centred with no target.
        A card floating beside a dialog goes right of the dialog (left when the screen has no room)."""
        self.adjustSize()
        owner = getattr(self, "anchor", None) or self.parentWidget()
        if self.isWindow() and owner is not None:
            try:
                frame = owner.frameGeometry()
            except RuntimeError:
                return
            if owner.width() >= 900:                       # a large window (a Viewer): over it, beside the target
                spot = self._spot(owner.rect(), hole)
                self.move(owner.mapToGlobal(spot))
                self.raise_()
                return
            screen = (owner.screen() or self.screen()).availableGeometry()
            x = frame.right() + 14
            if x + self.width() > screen.right():
                x = frame.left() - 14 - self.width()
            target_y = owner.mapToGlobal(hole.center()).y() if not hole.isEmpty() else frame.center().y()
            y = max(screen.top() + 8, min(target_y - self.height() // 2, screen.bottom() - self.height() - 8))
            self.move(max(screen.left() + 8, x), y)
            self.raise_()
            return
        self.move(self._spot(self.parentWidget().rect(), hole))
        self.raise_()

    def _spot(self, window: QRect, hole: QRect) -> QPoint:
        size = self.size()
        gap = 40                                  # clear of the outline and the first ring
        if hole.isEmpty():
            spot = window.center() - QPoint(size.width() // 2, size.height() // 2)
        else:
            candidates = [QPoint(hole.right() + gap, hole.center().y() - size.height() // 2),
                          QPoint(hole.left() - gap - size.width(), hole.center().y() - size.height() // 2),
                          QPoint(hole.center().x() - size.width() // 2, hole.bottom() + gap),
                          QPoint(hole.center().x() - size.width() // 2, hole.top() - gap - size.height())]
            def inside(point: QPoint) -> QPoint:           # slid into the window, keeping its side
                return QPoint(max(8, min(point.x(), window.width() - size.width() - 8)),
                              max(8, min(point.y(), window.height() - size.height() - 8)))

            clear = hole.adjusted(-gap // 2, -gap // 2, gap // 2, gap // 2)   # the target and its outline
            spot = None
            for candidate in candidates:
                candidate = inside(candidate)
                if not QRect(candidate, size).intersects(clear):
                    spot = candidate
                    break
            if spot is None:                               # no room anywhere: inside the target's corner
                spot = QPoint(hole.right() - size.width() - 12, hole.bottom() - size.height() - 12)
        spot.setX(max(8, min(spot.x(), window.width() - size.width() - 8)))
        spot.setY(max(8, min(spot.y(), window.height() - size.height() - 8)))
        return spot


class Tour(QObject):
    """Runs one part of the tutorial on a window."""

    finished = Signal(bool)                      # True: the part was completed (not ended early)

    def __init__(self, window: QWidget, steps: list[Step], part: str, on_end: Callable[[bool], None] | None = None,
                 lang: str | None = None):
        super().__init__(window)
        self.lang = lang if lang in ("zh", "en") else language()   # the tutorial's language, not the interface's
        self.window = window                     # the window the tutorial belongs to (the light may visit dialogs)
        self.steps = steps
        self.part = part
        self.index = -1
        self._on_end = on_end
        self.light = LightWave(window)
        self.card = Card(window)
        self.card.anchor = window
        self.light.companions = [self.card]
        self.card.back_button.clicked.connect(self.back)
        self.card.skip_button.clicked.connect(self.skip)
        self.card.end_button.clicked.connect(lambda: self.end(False))
        self.card.go_button.clicked.connect(self.go)
        self.card.show()
        self._watch = QTimer(self)
        self._watch.setInterval(150)
        self._watch.timeout.connect(self._check)
        self._ended = False
        self.went_back = False

    @property
    def step(self) -> Step | None:
        return self.steps[self.index] if 0 <= self.index < len(self.steps) else None

    def start(self) -> None:
        self.go_to(0)
        self._watch.start()

    def go_to(self, index: int) -> None:
        if self._ended:
            return
        if index >= len(self.steps):
            self.end(True)
            return
        self.index = max(0, index)
        self._show()

    def _show(self) -> None:
        step = self.step
        if step is None or self._ended:
            return
        context = getattr(self, "context", None)
        if step.remote and context is not None and context.remote_host(step.remote) is not None:
            self._run_remote(step.remote, context.remote_host(step.remote))
            return
        lang = self.lang
        words = BUTTONS[lang]
        title, body = step.text(lang)
        card = self.card
        part = step.part or self.part
        in_part = [s for s in self.steps if (s.part or self.part) == part]
        card.step_label.setText(f"{PARTS[part][lang]} · " +
                                words["step"].format(n=in_part.index(step) + 1, total=len(in_part)))
        card.title.setText(title)
        card.body.setText(fill(body))
        card.back_button.setText(words["back"])
        card.skip_button.setText(words["skip"])
        card.end_button.setText(words["end"])
        card.back_button.setVisible(self.index > 0 and not step.button)
        card.skip_button.setVisible(step.target is not None and step.done is not None)
        card.go_button.setVisible(bool(step.button))
        card.go_button.setText(words.get(step.button, words["next"]))
        card.end_button.setVisible(step.button != "finish")
        if step.button == "part_done":                   # a part done: mark it; go on, or stop here
            self._mark_done(part)
            following = self.steps[self.index + 1].part if self.index + 1 < len(self.steps) else ""
            if following:
                card.go_button.setText(words["next_part"].format(part=PARTS[following][lang]))
                card.end_button.setText(words["stop"])
            else:
                card.go_button.setText(words["finish"])
                card.end_button.setVisible(False)
                card.body.setText(fill(body) + "<br>" + words["again"])
        target = step.target() if step.target else None
        if target is not None:
            _scroll_into_view(target)
        window = target.window() if target is not None else self.window
        if target is None and (step.part or self.part) != "home":      # a card alone stays where the part is
            try:
                if self.light._window.isVisible():
                    window = self.light._window
            except RuntimeError:
                pass
        self._move_to(window)
        self.light.point_at(target)
        self.card.place_beside(self.light.hole())

    def _move_to(self, window: QWidget) -> None:
        """The light goes to the window holding the target (the home window or one of its dialogs). The card
        stays inside the home window; beside a dialog it floats next to it, so it covers none of the dialog."""
        if window is not self.light._window:
            self.light.stop()
            self.light = LightWave(window)
            self.light.companions = [self.card]
            self.card.anchor = window                    # the card is owned by the home window: survives dialogs
            _card_follows(self.card, window)
            self.card.show()
        if not window.isActiveWindow():
            window.raise_()
            window.activateWindow()
        self.card.raise_()

    def _run_remote(self, block: str, host) -> None:
        """The window is in the analysis process: its steps are played there; this side waits, then goes on
        after the block (or ends, when the tutorial was ended there)."""
        self._remote = block
        self.light.paused = True
        self.light.hide()
        self.card.hide()
        first = self.index
        last = max(i for i, s in enumerate(self.steps) if s.remote == block)

        def answer(message: dict) -> None:
            if message.get("cmd") != "tutorial_done" or message.get("block") != block or self._remote != block:
                return
            self._remote = None
            self.light.paused = False
            self.card.show()
            if message.get("completed"):
                self.go_to(last + 1)
            elif message.get("back"):
                self.go_to(max(0, first - 1))
            else:
                self.end(False)

        if not getattr(host, "_tutorial_hooked", False):
            host._tutorial_hooked = True
            host.message.connect(lambda message: getattr(host, "_tutorial_answer", lambda _m: None)(message))
        host._tutorial_answer = answer
        host.send({"cmd": "tutorial", "block": block, "lang": self.lang})

    def _index_of(self, key: str) -> int:
        return next((i for i, step in enumerate(self.steps) if step.key == key), self.index)

    def _check(self) -> None:
        step = self.step
        if step is None or self._ended or getattr(self, "_remote", None):
            return
        if step.alive is not None and step.fallback:
            try:
                alive = step.alive()
            except RuntimeError:
                alive = False
            if not alive:                                    # e.g. the dialog was closed: back to opening it
                if not any(s.key == step.fallback for s in self.steps):
                    self.went_back = True                    # a block played in the analysis process: the
                    self.end(False)                          # other process goes back to opening the window
                    return
                self.go_to(self._index_of(step.fallback))
                return
        if step.target is not None:
            self.card.place_beside(self.light.hole())        # follows the target when the window changes
        if step.done is not None:
            try:
                finished = step.done()
            except RuntimeError:
                finished = False
            if finished:
                self.go_to(self.index + 1)

    def _mark_done(self, part: str) -> None:
        self.done_parts = getattr(self, "done_parts", set()) | {part}
        try:
            from app.localization import get_localization_manager

            get_localization_manager().store.mark_tutorial_done(part)
        except Exception:  # noqa: BLE001
            pass

    def go(self) -> None:
        self.go_to(self.index + 1)

    def back(self) -> None:
        self.go_to(self.index - 1)

    def skip(self) -> None:
        step = self.step
        if step is not None and step.skip is not None:
            step.skip()
        self.go_to(self.index + 1)

    def end(self, completed: bool) -> None:
        if self._ended:
            return
        self._ended = True
        self._watch.stop()
        context = getattr(self, "context", None)
        if getattr(self, "_remote", None) and context is not None:        # stop the steps in the other process
            host = context.remote_host(self._remote)
            if host is not None:
                host.send({"cmd": "tutorial_stop"})
        self.light.stop()
        self.card.hide()
        self.card.deleteLater()
        if completed:
            self._mark_done(self.steps[-1].part or self.part)
        if self._on_end is not None:
            self._on_end(completed)
        self.finished.emit(completed)


def _find(item, name):
    if item.text(0) == name:
        return item
    for i in range(item.childCount()):
        found = _find(item.child(i), name)
        if found is not None:
            return found
    return None


def _open_viewers(browser) -> list:
    out = []
    for viewer in list(getattr(browser, "_viewers", [])):
        try:
            if viewer.isVisible():
                out.append(viewer)
        except RuntimeError:
            pass
    return out


_running: Tour | None = None


def running() -> Tour | None:
    return _running


def part_steps(ctx, part: str) -> list[Step]:
    from app.tutorial.parts import fitting, home, three_d, viewer

    builder = {"home": home.steps, "viewer": viewer.steps, "fitting": fitting.steps, "three_d": three_d.steps}[part]
    built = builder(ctx)
    for step in built:
        step.part = part
    return built


def start(browser, lang: str | None = None, parts=PART_ORDER) -> Tour | None:
    """Make the teaching database, open it in place of the current one and run ``parts`` (in order) in ``lang``
    ("zh" / "en"; the interface keeps its own language). A part played on its own gets what it needs first
    (the de-backgrounded file, its Viewer)."""
    global _running
    if _running is not None and not _running._ended:
        _running.card.raise_()
        return _running
    from app.tutorial.context import Context

    parts = [p for p in PART_ORDER if p in parts] or ["home"]
    previous = getattr(browser, "scanner_root", None)
    lang = lang if lang in ("zh", "en") else language()
    _stop_reading(browser)                               # the open database lets go of the HDF5 lock first
    root = data.make_database(lang)
    browser.begin_tutorial(str(root))
    ctx = Context(browser, lang, root)

    def ended(_completed: bool) -> None:
        global _running
        _running = None
        ctx.disconnect_all()
        ctx.close_windows()
        browser.end_tutorial(previous)
        data.remove(root)                                # now; again shortly (a file still closing) and at exit
        QTimer.singleShot(500, lambda: data.remove(root))

    browser.raise_()
    browser.activateWindow()
    steps = [step for part in parts for step in part_steps(ctx, part)]
    _running = Tour(browser, steps, parts[0], on_end=ended, lang=lang)
    _running.context = ctx
    if parts[0] != "home":                              # played on its own: the Viewer is opened for it
        QTimer.singleShot(0, lambda: _prepare(ctx, _running))
    else:
        _running.start()
    return _running


def _stop_reading(browser) -> None:
    """1.1.2 Windows: stop reading the database that is open (its scan and its metadata reading). While a large
    database was still being read, every HDF5 call of the window waited for that reading: making the teaching
    data and reading it froze the window and the tutorial stayed on its first page, its light still."""
    for name in ("_scan_worker", "_enrichment_worker"):
        worker = getattr(browser, name, None)
        try:
            if worker is not None and worker.isRunning():
                worker.cancel()
        except RuntimeError:
            pass


def _prepare(ctx, tour) -> None:
    if tour is None or tour._ended:
        return
    if ctx.browser.scan_result is None or ctx.entry_named(data.SWEEP) is None:   # the teaching database first
        QTimer.singleShot(150, lambda: _prepare(ctx, tour))
        return
    ctx.ensure_viewer()
    tour.start()


def start_home(browser, lang: str | None = None) -> Tour | None:
    """The Home part on its own."""
    return start(browser, lang, ["home"])


def start_from_anywhere(closing=None) -> Tour | None:
    """From Help or Settings: the language, then where to start (everything, or one part), on the home window
    (``closing`` is closed first)."""
    from PySide6.QtWidgets import QApplication

    from app.gui.browser_window import BrowserWindow

    browser = next((w for w in QApplication.topLevelWidgets() if isinstance(w, BrowserWindow) and w.isVisible()),
                   None)
    if browser is None:
        return None
    if closing is not None:
        closing.close()
    if running() is not None:
        running().card.raise_()
        return running()
    lang = choose_language(browser)
    if not lang:
        return None
    parts = choose_parts(browser, lang)
    return start(browser, lang, parts) if parts else None


def choose_parts(parent, lang: str) -> list[str] | None:
    """Everything from the start, or one part (the parts done are marked); None: cancelled."""
    from PySide6.QtWidgets import QMessageBox

    from app.localization.manager import keep_language

    try:
        from app.localization import get_localization_manager

        done = set(get_localization_manager().store.tutorial_done())
    except Exception:  # noqa: BLE001
        done = set()
    words = BUTTONS[lang]
    box = QMessageBox(parent)
    box.setObjectName("tutorialParts")
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("LabLogViewer")
    box.setText(words["choose"])
    keep_language(box)
    choices = {box.addButton(words["all"], QMessageBox.ButtonRole.AcceptRole): list(PART_ORDER)}
    for part in PART_ORDER:
        label = PARTS[part][lang] + (words["done_mark"] if part in done else "")
        choices[box.addButton(label, QMessageBox.ButtonRole.AcceptRole)] = [part]
    cancel = box.addButton(words["cancel"], QMessageBox.ButtonRole.RejectRole)
    for button in list(choices) + [cancel]:
        keep_language(button)
    box.exec()
    return choices.get(box.clickedButton())


# The two choices are written in their own language and are never translated.
ZH_CHOICE = "中文介紹"
EN_CHOICE = "English introduction"


def _language_buttons(box) -> dict:
    from PySide6.QtWidgets import QMessageBox

    from app.localization.manager import keep_language

    buttons = {"zh": box.addButton(ZH_CHOICE, QMessageBox.ButtonRole.AcceptRole),
               "en": box.addButton(EN_CHOICE, QMessageBox.ButtonRole.AcceptRole)}
    for button in buttons.values():
        keep_language(button)
    return buttons


def choose_language(parent) -> str | None:
    """Which language the tutorial speaks: 中文介紹 / English introduction (None: cancelled)."""
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox(parent)
    box.setObjectName("tutorialLanguage")
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("Beginner Tutorial")
    box.setText("Choose the language of the tutorial.")
    box.setInformativeText("The interface keeps its own language.")
    buttons = _language_buttons(box)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(buttons["zh" if language() == "zh" else "en"])
    box.exec()
    return next((lang for lang, button in buttons.items() if box.clickedButton() is button), None)


def ask_first_time(browser, store) -> bool:
    """Shown once, at the first start of a new install (the interface is in English then): welcome, and the
    tutorial at once in the language chosen — 中文介紹 or English introduction — or later (Help › Five-minute start,
    Settings › About). The interface stays in its own language. Existing users are never asked (the settings
    store marks them as asked)."""
    if store is None or not hasattr(store, "tutorial_asked") or store.tutorial_asked():
        return False
    from PySide6.QtWidgets import QMessageBox

    store.set_tutorial_asked()
    box = QMessageBox(browser)
    box.setObjectName("tutorialQuestion")
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle("LabLogViewer")
    box.setText("Welcome to LabLogViewer!")
    box.setInformativeText("Take a minute to follow the light through one real round? The tutorial uses simulated "
                           "data, deleted when it ends. Choose the language of the introduction; the interface "
                           "keeps its own language. You can also start it later from Help › Five-minute start or "
                           "Settings › About.")
    buttons = _language_buttons(box)
    box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(buttons["zh" if language() == "zh" else "en"])
    box.exec()
    chosen = next((lang for lang, button in buttons.items() if box.clickedButton() is button), None)
    if chosen:
        start(browser, chosen)                        # the whole tutorial, one part after the other
        return True
    return False


def run_block(block: str, lang: str, windows, send) -> Tour | None:
    """In the analysis process: play the steps of ``block`` ("fitting" / "three_d") on its window and tell the main
    process how it ended (``send({"cmd": "tutorial_done", "block", "completed", "back"})``)."""
    global _running
    from app.tutorial.parts import fitting, three_d

    module = fitting if block == "fitting" else three_d
    if _running is not None and not _running._ended:
        _running.end(False)
    home = windows.fit_window() if block == "fitting" else windows.three_d_window()
    if home is None:
        send({"cmd": "tutorial_done", "block": block, "completed": False, "back": True})
        return None
    steps = module.window_steps(windows)
    for step in steps:
        step.part = block
    tour = Tour(home, steps, block, lang=lang)

    def ended(completed: bool) -> None:
        global _running
        _running = None
        send({"cmd": "tutorial_done", "block": block, "completed": bool(completed), "back": tour.went_back})

    tour._on_end = ended
    _running = tour
    home.raise_()
    home.activateWindow()
    tour.start()
    import os

    if os.environ.get("LABLOGVIEWER_TUTORIAL_AUTOPLAY"):       # diagnostics / tests: play the block alone
        timer = QTimer(tour)
        timer.setInterval(1500)
        timer.timeout.connect(lambda: tour.go() if tour.step is not None and tour.step.button else tour.skip())
        timer.start()
    return tour


def stop_block() -> None:
    if _running is not None and not _running._ended:
        _running._on_end = None
        _running.end(False)
