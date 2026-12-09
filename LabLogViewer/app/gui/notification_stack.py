"""Stacked notification cards for the bell's list (v1.1.0).

Folded (the default) the newest card is on top and up to two more peek out below it, each 12 px lower, 4 %
narrower and a little fainter, like a small pile of cards. "Expand" spreads them into a column with a spring;
"Stack" folds them back. A new notice slides in from above while the others make room; a notice removed with
its ✕ or by swiping it to the right slides out and the rest close the gap. Opening the list does not mark
anything read: a notice stays unread until it is clicked or removed.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QPointF, QTimer, Signal
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from app.gui.help_folders import Spring

PEEK = 12                 # how far each card behind shows below the one in front
SHRINK = 0.04             # each card behind is this much narrower
VISIBLE_FOLDED = 3        # cards shown in the folded pile
GAP = 8                   # space between cards when expanded
SWIPE_DISMISS = 60        # px to the right that removes a card
DRAG_START = 6            # px before a press becomes a swipe


class _Card:
    def __init__(self, widget, *, entering: bool):
        self.widget = widget
        self.y = Spring(-20.0 if entering else 0.0, 260.0, 26.0)
        self.inset = Spring(0.0, 260.0, 26.0)
        self.alpha = Spring(0.0 if entering else 1.0, 260.0, 26.0)
        self.x = Spring(0.0, 300.0, 28.0)
        self.leaving = False
        self.effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(self.effect)

    def springs(self):
        return (self.y, self.inset, self.alpha, self.x)


class NoticeStack(QWidget):
    """Holds the notice cards and moves them; ``removed(id)`` when a card has slid out."""

    removed = Signal(int)
    expand_requested = Signal()
    height_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.expanded = False
        self.cards: dict[int, _Card] = {}
        self.order: list[int] = []
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._last = time.monotonic()
        self._press = None                         # (card id, press position, dragging?)
        self._target_height = 0

    # -- content -----------------------------------------------------------------------------------
    def set_cards(self, widgets: list, *, animate: bool) -> None:
        """``widgets`` newest first, each with ``record_id``. New ones slide in (when animating)."""
        keep = {w.record_id for w in widgets}
        for notice_id in [i for i in self.order if i not in keep and not self.cards[i].leaving]:
            self._drop(notice_id)
        for widget in widgets:
            card = self.cards.get(widget.record_id)
            if card is not None and card.widget is not widget:
                card.widget.deleteLater()
                card = None
            if card is None:
                widget.setParent(self)
                widget.installEventFilter(self)
                widget.show()
                card = _Card(widget, entering=animate)
                self.cards[widget.record_id] = card
        leaving = [i for i in self.order if self.cards.get(i) is not None and self.cards[i].leaving]
        self.order = [w.record_id for w in widgets] + [i for i in leaving if i not in keep]
        self._layout(jump=not animate)

    def set_expanded(self, expanded: bool) -> None:
        if expanded != self.expanded:
            self.expanded = expanded
            self._layout(jump=False)

    def dismiss(self, notice_id: int) -> None:
        """Slide a card out to the right; ``removed`` follows when it has gone."""
        card = self.cards.get(notice_id)
        if card is None or card.leaving:
            return
        card.leaving = True
        card.x.set(self.width() * 0.6 + 80)
        card.alpha.set(0.0)
        self._layout(jump=False)

    def _drop(self, notice_id: int) -> None:
        card = self.cards.pop(notice_id, None)
        if notice_id in self.order:
            self.order.remove(notice_id)
        if card is not None:
            card.widget.removeEventFilter(self)
            card.widget.hide()
            card.widget.deleteLater()

    # -- layout --------------------------------------------------------------------------------------
    def _active(self) -> list[int]:
        return [i for i in self.order if i in self.cards and not self.cards[i].leaving]

    def _layout(self, *, jump: bool) -> None:
        width = max(1, self.width())
        active = self._active()
        y = 0.0
        height = 0
        for index, notice_id in enumerate(active):
            card = self.cards[notice_id]
            card.widget.setFixedWidth(width)
            card.widget.adjustSize()
            h = card.widget.sizeHint().height()
            card.widget.resize(width, h)
            if self.expanded:
                target_y, inset, alpha = y, 0.0, 1.0
                y += h + GAP
                height = int(y - GAP)
            else:
                shown = index < VISIBLE_FOLDED
                target_y = index * PEEK if shown else (VISIBLE_FOLDED - 1) * PEEK
                inset = width * SHRINK * index / 2 if shown else width * SHRINK * (VISIBLE_FOLDED - 1) / 2
                alpha = (1.0 - 0.18 * index) if shown else 0.0
                if index == 0:
                    height = h + PEEK * (min(len(active), VISIBLE_FOLDED) - 1)
            depth = 1.0 if (self.expanded or index == 0) else 0.5     # cards behind float lower (Solara)
            if getattr(card.widget, "depth", None) != depth:
                card.widget.depth = depth
                card.widget.update()
            springs = ((card.y, target_y), (card.inset, inset), (card.alpha, alpha))
            for spring, target in springs:
                if jump:
                    spring.jump(target)
                else:
                    spring.set(target)
            if not card.leaving and not (self._press and self._press[0] == notice_id and self._press[2]):
                card.x.set(0.0)
        for notice_id in reversed(active):          # the newest card on top
            self.cards[notice_id].widget.raise_()
        self._target_height = max(height, 0)
        self.setMinimumHeight(self._target_height)
        self.height_changed.emit(self._target_height)
        self._apply()
        self._last = time.monotonic()
        if not jump:
            self._timer.start()

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self._layout(jump=not self._timer.isActive())    # a new width; a moving card keeps moving
        else:
            self._apply()                                    # only taller / shorter: nothing jumps

    def _apply(self) -> None:
        width = max(1, self.width())
        for notice_id, card in self.cards.items():
            inset = max(0.0, card.inset.value)
            card.widget.setFixedWidth(max(40, int(width - 2 * inset)))
            card.widget.move(int(inset + card.x.value), int(card.y.value))
            card.effect.setOpacity(max(0.0, min(1.0, card.alpha.value)))

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, now - self._last)
        self._last = now
        moving = False
        for card in list(self.cards.values()):
            for spring in card.springs():
                spring.step(dt)
                moving = moving or not spring.settled()
        self._apply()
        for notice_id in [i for i, c in self.cards.items() if c.leaving and c.alpha.value < 0.03]:
            self._drop(notice_id)
            self.removed.emit(notice_id)
        if not moving:
            self._timer.stop()

    # -- swipe to remove ------------------------------------------------------------------------------
    def eventFilter(self, watched, event):  # noqa: N802 - Qt API
        notice_id = getattr(watched, "record_id", None)
        if notice_id not in self.cards:
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            self._press = (notice_id, event.globalPosition(), False)
            return False
        if kind == QEvent.Type.MouseMove and self._press and self._press[0] == notice_id:
            dx = event.globalPosition().x() - self._press[1].x()
            dragging = self._press[2] or abs(dx) > DRAG_START
            if dragging:
                self._press = (notice_id, self._press[1], True)
                card = self.cards[notice_id]
                card.x.jump(max(0.0, dx))               # only to the right
                self._apply()
                return True
            return False
        if kind == QEvent.Type.MouseButtonRelease and self._press and self._press[0] == notice_id:
            _, start, dragging = self._press
            self._press = None
            if dragging:
                if event.globalPosition().x() - start.x() > SWIPE_DISMISS:
                    self.dismiss(notice_id)
                else:
                    self.cards[notice_id].x.set(0.0)
                    self._timer.start()
                return True                              # a swipe is not a click
            if not self.expanded and self._active() and notice_id != self._active()[0]:
                self.expand_requested.emit()             # a card peeking behind: open the pile
                return True
        return False

    def position_of(self, notice_id: int) -> QPointF:
        card = self.cards[notice_id]
        return QPointF(card.x.value, card.y.value)
