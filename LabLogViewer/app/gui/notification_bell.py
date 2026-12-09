"""The notification bell (Browser window, top right) with its list, and the update preview.

The bell shows a red count of unread notices. Clicking it opens a list of the latest notices; an
update notice shows its first lines and "… more", which opens the full preview (every change,
grouped, with "Skip this version"). The same notices appear above the desktop pet when one is shown.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

import math

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from app.core import notifications
from app.icons import make_icon_only

PANEL_WIDTH = 380
RING_MS = 600              # v1.1.0: a new notice rings the bell: SWINGS swings left / right in RING_MS,
SWINGS = 5                 # hung from its top and dying away like a real bell
RING_ANGLE = 22.0          # degrees of the first swing
PANEL_MAX_HEIGHT = 440


def _language(localizer) -> str:
    return "zh" if str(getattr(localizer, "language", "en")).startswith("zh") else "en"


def _stamp(iso: str, text=None) -> str:
    try:
        then = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    if text is None:
        return then.strftime("%Y-%m-%d %H:%M")
    seconds = max(0, int((datetime.now() - then).total_seconds()))
    if seconds < 60:
        return text("notice.ago.now")
    if seconds < 3600:
        return text("notice.ago.min").format(n=seconds // 60)
    if seconds < 86400:
        return text("notice.ago.hour").format(n=seconds // 3600)
    return text("notice.ago.day").format(n=seconds // 86400)


KIND_BADGE = {"update": ("↑", "#0A84FF"), "measurement": ("✓", "#30D158"),
              "streak": ("★", "#FF9F0A"), "levelup": ("▲", "#BF5AF2")}


def _dark() -> bool:
    from PySide6.QtWidgets import QApplication

    return QApplication.palette().window().color().lightness() < 128


def _solara_on() -> bool:
    """Solara (not liquid glass) is the look in use."""
    try:
        from app.solara.engine import engine

        return bool(engine().active)
    except Exception:  # noqa: BLE001
        return False


def _glass(dark: bool) -> dict:
    if dark:
        return {"card": "rgba(44,48,58,205)", "solid": "rgba(44,48,58,250)", "edge": "rgba(255,255,255,55)",
                "fg": "#F5F5F7", "dim": "rgba(245,245,247,160)"}
    return {"card": "rgba(250,250,252,205)", "solid": "rgba(250,250,252,250)", "edge": "rgba(0,0,0,30)",
            "fg": "#1D1D1F", "dim": "rgba(29,29,31,150)"}


class UpdatePreviewDialog(QDialog):
    """Every change of one update, grouped, with the choice to skip that version."""

    def __init__(self, localizer, record: dict, parent=None):
        super().__init__(parent)
        self.localizer, self.record = localizer, record
        text = localizer.text
        details = record.get("details") or {}
        version = details.get("version") or record.get("params", {}).get("version", "")
        self.setObjectName("updatePreviewDialog")
        self.setWindowTitle(text("notice.update_title").format(version=version))
        self.resize(540, 480)
        layout = QVBoxLayout(self)
        heading = QLabel(text("notice.update_title").format(version=version))
        heading.setStyleSheet("font-size: 17px; font-weight: 700;")
        layout.addWidget(heading)
        lines = notifications.update_lines(record, _language(localizer))
        sub = [text("notice.update_date").format(date=details["date"])] if details.get("date") else []
        if lines:
            sub.append(text("notice.update_count").format(n=len(lines)))
        if sub:
            layout.addWidget(QLabel(" · ".join(sub)))
        self.body = QTextBrowser()
        self.body.setObjectName("updatePreviewBody")
        self.body.setOpenLinks(False)
        glass = _glass(_dark())
        self.body.setStyleSheet(f"QTextBrowser {{ background: {glass['card']}; border: 1px solid {glass['edge']};"
                                f" border-radius: 16px; padding: 8px; color: {glass['fg']}; }}")
        self.body.setHtml(self._html(details))
        layout.addWidget(self.body, 1)
        buttons = QDialogButtonBox()
        from app.core import hub_update

        self.update_button = None
        if hub_update.can_install(details):             # v2.1.2: install from the lab hub without a browser
            self.update_button = buttons.addButton(text("update.now"), QDialogButtonBox.ButtonRole.AcceptRole)
            self.update_button.setObjectName("updateNowButton")
            self.update_button.clicked.connect(self._update_now)
        self.skip_button = buttons.addButton(text("notice.skip"), QDialogButtonBox.ButtonRole.ActionRole)
        self.close_button = buttons.addButton(text("notice.close"), QDialogButtonBox.ButtonRole.RejectRole)
        self.skip_button.clicked.connect(self._skip)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        notifications.mark_read(record["id"])

    def _html(self, details: dict) -> str:
        language = _language(self.localizer)
        text = self.localizer.text
        groups = []
        for category in ("new", "improved", "fixed"):
            rows = [(e.get(language) or e.get("en") or e.get("zh") or "") for e in details.get("items", [])
                    if e.get("category") == category]
            rows = [r for r in rows if r]
            if rows:
                groups.append(f"<h3>{escape(text('notice.cat.' + category))}</h3><ul>"
                              + "".join(f"<li>{escape(r)}</li>" for r in rows) + "</ul>")
        return "".join(groups) or f"<p>{escape(text('notice.update_none'))}</p>"

    def _update_now(self) -> None:
        from app.gui.hub_updates import install_now

        details = dict(self.record.get("details") or {})
        details.setdefault("version", self.record.get("params", {}).get("version", ""))
        if install_now(self, self.localizer, details):
            self.accept()

    def _skip(self) -> None:
        version = (self.record.get("details") or {}).get("version") or self.record.get("params", {}).get("version")
        if version:
            notifications.skip_version(str(version))
        notifications.remove(self.record["id"])
        self.accept()


class _Row(QFrame):
    activated = Signal(int)
    more_requested = Signal(int)
    dismiss_requested = Signal(int)            # v1.1.0: ✕ (or a swipe, handled by the stack)

    def __init__(self, localizer, record: dict):
        super().__init__()
        self.record_id = record["id"]
        shown = notifications.describe(record, localizer.text, _language(localizer))
        colors = _glass(_dark())
        self.setObjectName("noticeRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.depth = 1.0                       # set by the pile: cards behind float lower (Solara)
        self._solara_ink = None
        self._read = bool(shown["read"])
        if _solara_on():
            self._style_solara()
        else:
            self.setStyleSheet(    # v1.1.0: nearly solid, so a pile shows only the edges of the cards behind
                f"#noticeRow {{ background: {colors['solid']}; border: 1px solid {colors['edge']}; border-radius: 18px; }}"
                f"#noticeRow QLabel {{ background: transparent; color: {colors['fg']}; }}"
                f"#noticeRow QLabel#noticeStamp {{ color: {colors['dim']}; font-size: 12px; }}"
                "#noticeRow QPushButton#noticeMore { background: transparent; border: none; color: #0A84FF; padding: 0; }")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(12)
        glyph, tint = KIND_BADGE.get(record["kind"], ("•", "#8E8E93"))
        self.tint = tint
        badge = QLabel(glyph)
        badge.setObjectName("noticeBadge")
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(f"#noticeBadge {{ background: {tint}; color: white; border-radius: 10px; font-size: 18px;"
                            " font-weight: 700; }")
        if _solara_on():                       # Solara: the tile is painted under it on G3 corners
            badge.setStyleSheet("#noticeBadge { background: transparent; color: white; font-size: 18px;"
                                " font-weight: 700; }")
        outer.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(2)
        head = QHBoxLayout()
        title = QLabel()
        font = title.font(); font.setBold(True); title.setFont(font)
        title.setWordWrap(True)
        self.title_label, self._title = title, shown["title"]
        self.set_read(self._read)
        head.addWidget(title, 1)
        stamp = QLabel(_stamp(shown["time"], localizer.text))
        stamp.setObjectName("noticeStamp")
        head.addWidget(stamp, 0, Qt.AlignmentFlag.AlignTop)
        close = QToolButton()
        close.setObjectName("noticeDismiss")
        close.setText("✕")
        close.setAutoRaise(True)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setToolTip(localizer.text("notice.dismiss"))
        close.setStyleSheet(f"#noticeDismiss {{ border: none; background: transparent; color: {colors['dim']};"
                            " font-size: 12px; padding: 0 2px; }")
        close.clicked.connect(lambda: self.dismiss_requested.emit(self.record_id))
        self.close_button = close
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(head)
        body = QLabel(shown["body"]); body.setWordWrap(True)
        column.addWidget(body)
        for line in shown["lines"]:
            item = QLabel("· " + line); item.setWordWrap(True)
            column.addWidget(item)
        self.more_button = None
        if shown["more"]:
            self.more_button = QPushButton(localizer.text("notice.more"))
            self.more_button.setObjectName("noticeMore")
            self.more_button.setFlat(True)
            self.more_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.more_button.clicked.connect(lambda: self.more_requested.emit(self.record_id))
            column.addWidget(self.more_button, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addLayout(column, 1)

    def set_read(self, read: bool) -> None:
        self._read = read
        if _solara_on() and not read:          # Solara: the unread dot takes the light's accent colour
            from app.solara.engine import engine

            dot = f"<span style='color:{engine().palette.accent}'>●</span> "
            self.title_label.setTextFormat(Qt.TextFormat.RichText)
            self.title_label.setText(dot + escape(self._title))
        else:
            self.title_label.setTextFormat(Qt.TextFormat.PlainText)
            self.title_label.setText(("● " if not read else "") + self._title)

    # -- v1.1.0: Solara look — a raised card lit by the Solara light, its badge on G3 corners ------------
    def _style_solara(self) -> None:
        from app.solara.engine import engine

        palette = engine().palette
        self._solara_ink = palette.ink
        self.setStyleSheet(
            "#noticeRow { background: transparent; border: none; }"
            f"#noticeRow QLabel {{ background: transparent; color: {palette.ink}; }}"
            f"#noticeRow QLabel#noticeStamp {{ color: {palette.sub}; font-size: 12px; }}"
            "#noticeRow QLabel#noticeBadge { background: transparent; color: white; font-size: 18px; font-weight: 700; }"
            f"#noticeRow QToolButton#noticeDismiss {{ border: none; background: transparent; color: {palette.sub};"
            " font-size: 12px; padding: 0 2px; }"
            f"#noticeRow QPushButton#noticeMore {{ background: transparent; border: none; color: {palette.accent};"
            " padding: 0; }")

    def paintEvent(self, event):  # noqa: N802 - Qt API
        if not _solara_on():
            return super().paintEvent(event)
        from PySide6.QtCore import QRectF

        from app.solara.engine import engine
        from app.solara.geometry import g3_path
        from app.solara.paint import L1, paint_raised

        light = engine()
        if light.palette.ink != self._solara_ink:              # the light moved on: follow its colours
            self._style_solara()
            self.set_read(self._read)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(3, 2, -3, -5)       # room for the short shadow
        paint_raised(painter, card, min(16.0, 0.42 * card.height()), L1 * self.depth, light.state, light.palette,
                     light.palette.surface, density=light.density)
        badge = self.findChild(QLabel, "noticeBadge")
        if badge is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.tint))
            painter.drawPath(g3_path(QRectF(badge.geometry()), 10.0))
        painter.end()

    def mouseReleaseEvent(self, event):
        self.activated.emit(self.record_id)
        super().mouseReleaseEvent(event)


class NotificationPanel(QFrame):
    """The popup list; rebuilt whenever it is opened or the notices change."""

    changed = Signal()

    def __init__(self, localizer, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.localizer = localizer
        self.setObjectName("notificationPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedWidth(PANEL_WIDTH)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(8)
        top = QHBoxLayout()
        self.mark_button = QPushButton(); self.mark_button.setObjectName("noticeMarkAll")
        self.clear_button = QPushButton(); self.clear_button.setObjectName("noticeClear")
        self.settings_button = QToolButton(); self.settings_button.setObjectName("noticeSettings")
        self.settings_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.mark_button.clicked.connect(self._mark_all)
        self.clear_button.clicked.connect(self._clear)
        self.expand_button = QPushButton(); self.expand_button.setObjectName("noticeExpand")
        self.expand_button.clicked.connect(lambda: self.set_expanded(not self.stack.expanded))
        top.addWidget(self.mark_button); top.addWidget(self.clear_button); top.addStretch(1)
        top.addWidget(self.expand_button)
        top.addWidget(self.settings_button)
        outer.addLayout(top)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        outer.addWidget(self.scroll)
        # v1.1.0: the cards are a pile (folded) or a column (expanded), moved with springs
        from app.gui.notification_stack import NoticeStack

        self.content = QWidget()
        column = QVBoxLayout(self.content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.empty = QLabel()
        self.empty.setObjectName("noticeEmpty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(90)
        column.addWidget(self.empty)
        self.stack = NoticeStack(self.content)
        self.stack.removed.connect(self._row_removed)
        self.stack.expand_requested.connect(lambda: self.set_expanded(True))
        self.stack.height_changed.connect(self._fit_height)
        column.addWidget(self.stack)
        column.addStretch(1)
        self.scroll.setWidget(self.content)
        self.rows = []
        self.settings_menu = QMenu(self.settings_button)
        self.settings_button.setMenu(self.settings_menu)
        self.refresh()

    def refresh(self, animate: bool = True) -> None:
        text = self.localizer.text
        colors = _glass(_dark())
        small = (f"QPushButton, QToolButton {{ background: {colors['card']}; border: 1px solid {colors['edge']};"
                 f" border-radius: 12px; padding: 4px 12px; color: {colors['fg']}; }}"
                 "QToolButton::menu-indicator { image: none; }")
        if _solara_on():                       # v1.1.0: Solara's own buttons (it paints them)
            small = "QToolButton::menu-indicator { image: none; }"
        for widget in (self.mark_button, self.clear_button, self.settings_button, self.expand_button):
            widget.setStyleSheet(small)
        self.mark_button.setText(text("notice.mark_all"))
        self.clear_button.setText(text("notice.clear"))
        self.settings_button.setText("⚙")
        self.settings_button.setStyleSheet(
            small + f"QToolButton {{ font-size: 22px; padding: 0 8px; border-radius: 16px; }}")
        self.settings_button.setMinimumSize(40, 32)
        self.settings_button.setToolTip(text("notice.settings"))
        self._build_menu()
        records = notifications.items()
        glass = _glass(_dark())
        self.empty.setText(text("notice.empty"))
        if _solara_on():
            from app.solara.engine import engine

            palette = engine().palette
            self.empty.setStyleSheet(f"#noticeEmpty {{ background: {palette.surface}; border: 1px solid {palette.seam};"
                                     f" border-radius: 16px; color: {palette.sub}; }}")
        else:
            self.empty.setStyleSheet(f"#noticeEmpty {{ background: {glass['card']}; border: 1px solid {glass['edge']};"
                                     f" border-radius: 18px; color: {glass['fg']}; }}")
        self.empty.setVisible(not records)
        self.stack.setVisible(bool(records))
        existing = {row.record_id: row for row in self.rows}
        rows = []
        for record in records:
            row = existing.get(record["id"])
            if row is None:
                row = _Row(self.localizer, record)
                row.activated.connect(self._row_activated)
                row.more_requested.connect(self.open_preview)
                row.dismiss_requested.connect(self.stack.dismiss)
            else:
                row.set_read(bool(record.get("read")))
            rows.append(row)
        self.rows = rows
        self.stack.set_cards(rows, animate=animate and self.isVisible())
        self.expand_button.setText(text("notice.stack") if self.stack.expanded else text("notice.expand"))
        self.expand_button.setVisible(len(records) > 1)
        self.mark_button.setEnabled(notifications.unread_count() > 0)
        self.clear_button.setEnabled(bool(records))
        self._fit_height(self.stack.minimumHeight() if records else 90)

    def set_expanded(self, expanded: bool) -> None:
        self.stack.set_expanded(expanded)
        text = self.localizer.text
        self.expand_button.setText(text("notice.stack") if expanded else text("notice.expand"))

    def _fit_height(self, height: int) -> None:
        if not notifications.items():
            height = 90
        self.scroll.setFixedHeight(min(PANEL_MAX_HEIGHT, max(90, height)) + 4)
        self.adjustSize()

    def _row_removed(self, notice_id: int) -> None:
        """A card slid out (✕ or swipe): the notice is gone, which also counts as seen."""
        self.rows = [row for row in self.rows if row.record_id != notice_id]
        notifications.remove(notice_id)
        self.changed.emit()

    def _build_menu(self) -> None:
        text = self.localizer.text
        self.settings_menu.clear()
        state = notifications.load()["prefs"]
        mute = QAction(text("notice.mute"), self.settings_menu, checkable=True)
        mute.setChecked(state["muted"])
        mute.toggled.connect(lambda on: (notifications.set_muted(on), self.changed.emit()))
        self.settings_menu.addAction(mute)
        self.settings_menu.addSeparator()
        self.kind_actions = {}
        for kind in notifications.KINDS:
            action = QAction(text(f"notice.kind.{kind}"), self.settings_menu, checkable=True)
            action.setChecked(state["kinds"][kind])
            action.setEnabled(not state["muted"])
            action.toggled.connect(lambda on, k=kind: (notifications.set_kind_enabled(k, on), self.changed.emit()))
            self.settings_menu.addAction(action)
            self.kind_actions[kind] = action
        self.mute_action = mute

    def _row_activated(self, notice_id: int) -> None:
        notifications.mark_read(notice_id)
        self.refresh(animate=False)
        self.changed.emit()

    def _mark_all(self) -> None:
        notifications.mark_all_read()
        self.refresh()
        self.changed.emit()

    def _clear(self) -> None:
        notifications.clear()
        self.refresh()
        self.changed.emit()

    def open_preview(self, notice_id: int) -> UpdatePreviewDialog | None:
        record = notifications.get(notice_id)
        if record is None:
            return None
        self.hide()
        dialog = UpdatePreviewDialog(self.localizer, record, self.parentWidget())
        dialog.finished.connect(lambda *_: self.changed.emit())
        self.preview = dialog
        dialog.show()
        dialog.raise_()
        return dialog


class BellButton(QToolButton):
    """Toolbar bell with an unread count; also hands new notices to the desktop pet."""

    _event = Signal(str, object)           # notifications may arrive from any thread

    def __init__(self, localizer, size: int, parent=None):
        super().__init__(parent)
        self.localizer = localizer
        self.setObjectName("notificationBell")
        make_icon_only(self, "bell", localizer.text("notice.bell"), size, flat=True)
        self.panel = None
        self._icon_size = self.iconSize()
        self._badge = notifications.unread_count()       # the count drawn (updated after the presses)
        from PySide6.QtCore import QVariantAnimation

        self._press = QVariantAnimation(self)
        self._press.setStartValue(0.0)
        self._press.setEndValue(1.0)
        self._press.setDuration(RING_MS)
        self._press.valueChanged.connect(self._swung)
        self._press.finished.connect(self._press_done)
        self._angle = 0.0
        self._event.connect(self._on_event)
        self._listener = lambda event, record: self._event.emit(event, record)
        notifications.add_listener(self._listener)
        self.destroyed.connect(lambda *_: notifications.remove_listener(self._listener))
        self.clicked.connect(self.show_panel)
        if hasattr(localizer, "language_changed"):
            localizer.language_changed.connect(self._sync)
        self._sync()

    def unread(self) -> int:
        return notifications.unread_count()

    def _paint_swinging(self) -> None:
        """The button as usual, its bell turned by ``_angle`` about the top of the bell (where it hangs)."""
        from PySide6.QtWidgets import QStyle, QStyleOptionToolButton, QStylePainter

        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        icon = self.icon()                     # the button's own icon (a style may hand a blank one in option)
        option.icon = QIcon()
        option.text = ""
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)
        size = self.iconSize()
        mode = QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled
        pixmap = icon.pixmap(size, mode)
        if pixmap.isNull():
            pixmap = icon.pixmap(size)
        left = (self.width() - size.width()) / 2
        top = (self.height() - size.height()) / 2
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(left + size.width() / 2, top + size.height() * 0.08)    # the hanging point
        painter.rotate(self._angle)
        painter.drawPixmap(QRectF(-size.width() / 2, -size.height() * 0.08, size.width(), size.height()),
                           pixmap, QRectF(pixmap.rect()))
        painter.end()

    # -- v1.1.0: a new notice "presses" the bell 5 times in 0.5 s, like a finger tapping it ---------------
    def ring(self) -> None:
        self._press.stop()
        self._press.start()

    def _swung(self, value) -> None:
        t = float(value)
        # SWINGS half swings (left, right, left ...) whose size dies away to rest
        self._angle = RING_ANGLE * (1.0 - t) ** 1.4 * math.sin(math.pi * SWINGS * t)
        self.update()

    def _press_done(self) -> None:
        self._angle = 0.0
        self._badge = self.unread()
        self.update()

    def _sync(self) -> None:
        n = self.unread()
        if self._press.state() != self._press.State.Running:
            self._badge = n
        label = self.localizer.text("notice.bell_unread").format(n=n) if n else self.localizer.text("notice.bell")
        self.setToolTip(label)
        self.setAccessibleName(label)
        self.update()

    def _on_event(self, event: str, record) -> None:
        if event == "added" and record is not None:
            self.ring()                                   # the count changes once the presses are done
        self._sync()
        if self.panel is not None and self.panel.isVisible():
            self.panel.refresh()
        if event == "added" and record is not None:
            self._tell_pet(record)

    def _tell_pet(self, record: dict) -> None:
        try:
            from app.pet.manager import manager

            mgr = manager()
            if mgr is None:
                return
            shown = notifications.describe(record, self.localizer.text, _language(self.localizer))
            mgr.notice(shown["title"], shown["body"], on_click=self.show_panel)
        except Exception:
            pass

    def show_panel(self) -> NotificationPanel:
        if self.panel is None:
            self.panel = NotificationPanel(self.localizer, self.window())
            self.panel.changed.connect(self._sync)
        self.panel.refresh()
        below = self.mapToGlobal(QPoint(self.width(), self.height() + 4))
        self.panel.move(below.x() - self.panel.width(), below.y())
        self.panel.show()
        self.panel.raise_()
        return self.panel

    def paintEvent(self, event):
        if abs(self._angle) < 0.05:
            super().paintEvent(event)
        else:
            self._paint_swinging()
        n = self._badge
        if not n:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        label = str(n) if n < 100 else "99+"
        font = QFont(self.font()); font.setPixelSize(10); font.setBold(True)
        painter.setFont(font)
        width = max(16, painter.fontMetrics().horizontalAdvance(label) + 8)
        rect = QRect(self.width() - width - 1, 1, width, 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FF3B30"))
        painter.drawRoundedRect(rect, 8, 8)
        painter.setPen(QColor("white"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
