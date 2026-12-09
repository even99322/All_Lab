"""v1.1.0: the bell presses itself 5 times in 0.5 s; its list is a pile of cards (fold / expand, slide in / out)."""

from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def localizer(qapp):
    from app.localization import initialize_localization

    return initialize_localization(qapp)


def _wait(qapp, ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)


def _streaks(n, count):
    for days in (7, 14, 30, 60, 100)[:count]:
        n.add("streak", {"days": days})


def test_new_notice_rings_the_bell_left_and_right(qapp, localizer):
    from app.core import notifications as n
    from app.gui.notification_bell import RING_MS, SWINGS, BellButton

    assert (RING_MS, SWINGS) == (600, 5)
    bell = BellButton(localizer, 24)
    bell.show()
    angles, badges = [], []
    bell._press.valueChanged.connect(lambda _v: (angles.append(bell._angle), badges.append(bell._badge)))
    n.add("streak", {"days": 7})
    _wait(qapp, 800)
    signs = [a > 0 for a in angles if abs(a) > 0.5]
    swings = 1 + sum(1 for x, y in zip(signs, signs[1:]) if x != y)
    assert swings == SWINGS                                           # left, right, left, right, left
    first = max(abs(a) for a in angles[: len(angles) // 3])
    last = max(abs(a) for a in angles[-len(angles) // 4:])
    assert first > 12 and last < first / 3                            # it dies away like a real bell
    assert set(badges) == {0}                                         # the red count waits for the ring...
    assert bell._badge == 1 and bell._angle == 0.0                    # ...and shows when it stops
    bell.close()


def test_folded_pile_expand_and_unread_until_clicked_or_removed(qapp, localizer):
    from app.core import notifications as n
    from app.gui.notification_bell import BellButton

    _streaks(n, 4)
    bell = BellButton(localizer, 24)
    bell.show()
    panel = bell.show_panel()
    _wait(qapp, 300)
    stack = panel.stack
    ids = [r["id"] for r in n.items()]
    ys = [stack.cards[i].y.value for i in ids]
    assert ys[:3] == pytest.approx([0, 12, 24], abs=1)                    # folded: each 12 px lower
    widths = [stack.cards[i].widget.width() for i in ids[:3]]
    assert widths[0] > widths[1] > widths[2]                              # and narrower behind
    assert stack.cards[ids[3]].alpha.value < 0.05                         # only three show
    assert n.unread_count() == 4                                          # opening is not reading
    panel.expand_button.click()
    _wait(qapp, 600)
    ys = [stack.cards[i].y.value for i in ids]
    assert all(b > a + 30 for a, b in zip(ys, ys[1:]))                    # expanded: a column
    stack.cards[ids[1]].widget.activated.emit(ids[1])                    # a click reads one
    assert n.unread_count() == 3
    stack.cards[ids[0]].widget.close_button.click()                       # ✕ slides it out, then it is gone
    _wait(qapp, 700)
    assert ids[0] not in [r["id"] for r in n.items()] and n.unread_count() == 2
    panel.set_expanded(False)
    panel.close()
    bell.close()


def test_swipe_right_removes_a_card_and_a_short_swipe_springs_back(qapp, localizer):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from app.core import notifications as n
    from app.gui.notification_bell import BellButton

    _streaks(n, 2)
    bell = BellButton(localizer, 24)
    bell.show()
    panel = bell.show_panel()
    _wait(qapp, 300)
    top = n.items()[0]["id"]
    card = panel.stack.cards[top].widget
    QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(40, 20))
    QTest.mouseMove(card, QPoint(70, 20))                                 # 30 px: not enough
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(70, 20))
    _wait(qapp, 500)
    assert panel.stack.cards[top].x.value == pytest.approx(0, abs=1) and len(n.items()) == 2
    assert n.unread_count() == 2                                          # a swipe is not a click
    QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(40, 20))
    QTest.mouseMove(card, QPoint(140, 20))                                # 100 px: removed
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(140, 20))
    _wait(qapp, 700)
    assert [r["id"] for r in n.items()] != [] and top not in [r["id"] for r in n.items()]
    panel.close()
    bell.close()


def test_a_new_notice_slides_into_the_open_list(qapp, localizer):
    from app.core import notifications as n
    from app.gui.notification_bell import BellButton

    _streaks(n, 1)
    bell = BellButton(localizer, 24)
    bell.show()
    panel = bell.show_panel()
    _wait(qapp, 300)
    n.add("streak", {"days": 14})
    qapp.processEvents()
    newest = n.items()[0]["id"]
    card = panel.stack.cards[newest]
    assert card.y.value < 0 and card.alpha.value < 0.5                    # starts above, faint
    _wait(qapp, 600)
    assert card.y.value == pytest.approx(0, abs=1) and card.alpha.value > 0.95
    panel.close()
    bell.close()


def test_swinging_bell_stays_visible_under_solara(qapp, localizer):
    """Under Solara the style handed a blank icon to the swing painter: the bell vanished while ringing."""
    from app.gui.notification_bell import BellButton
    from app.solara.style import install_solara_style
    from app.theme import initialize_theme

    theme = initialize_theme(qapp, localizer.store)
    install_solara_style(qapp)
    theme.set_mode("moonlight")
    bell = BellButton(localizer, 40)
    bell.show()
    qapp.processEvents()
    bell._press.start()
    bell._press.pause()
    bell._press.setCurrentTime(50)                                    # well into the first swing
    qapp.processEvents()
    swinging = bell.grab().toImage()
    background = swinging.pixelColor(1, 1)
    drawn = sum(1 for x in range(0, swinging.width(), 2) for y in range(0, swinging.height(), 2)
                if swinging.pixelColor(x, y) != background)
    assert drawn > 20                                                 # the bell is there while it swings
    bell._press.stop()
    bell._press_done()
    assert bell.grab().toImage() != swinging                          # and it is turned while swinging
    bell.close()
    theme.set_mode("system")
