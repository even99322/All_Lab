"""🎓 新手教學：每一步標得到東西、不改儀器設定、可以隨時結束；說明裡「照著做一次」的步驟真的做得出來。"""
import pytest
from PyQt6 import QtTest, QtWidgets

from labcontrol.scheme.domain import FREQ, TIME

from tests.test_domain_layout import gui, lab, pump, win  # noqa: F401
from tests.test_wave_gui import WAVE, _live, _unit


@gui
@pytest.mark.parametrize("which", ["main", "wave"])
def test_every_step_points_at_something(win, which, monkeypatch):  # noqa: F811
    win.station.connect_all()
    win.live.vna.reload()
    writes = []
    backend = win.live.vna.backend
    monkeypatch.setattr(backend, "set", lambda *a, **k: writes.append(a), raising=False)
    win.start_tour(which)
    t = win._tour
    assert t.card.isVisible() and win.domain.key == (FREQ if which == "main" else TIME)
    n = len(t.steps)
    for i in range(n):
        assert t.index == i and t.title.text() == t.steps[i].title and f"{i + 1} / {n}" == t.count.text()
        if t.step.targets:                                                    # 第一個想標的就看得到（不是退而求其次）
            assert pump(lambda: t.target() is not None and t.target() is t.step.targets[0](win)), t.step.title
            t.place()
            assert not t.note.isVisible() and not t.shade.hole.isEmpty()
            assert not t.shade.mask().contains(t.shade.hole.center())         # 洞裡的東西照樣按得到
        assert win.rect().contains(t.card.geometry()), t.step.title           # 說明卡不會跑出視窗
        assert t.card.height() >= t.text.heightForWidth(t.text.width())        # 文字沒被切掉
        t.b_next.click()
    assert win._tour is None and writes == [] and not win.monitor.busy


@gui
def test_back_escape_resize_and_not_connected(win):  # noqa: F811
    win.start_tour("wave")                                                    # 還沒連線：也能看，會說要先連
    t = win._tour
    for _ in range(5):
        t.b_next.click()
    assert t.title.text().startswith("5") and t.note.isVisible() and "先連上儀器" in t.note.text()
    t.b_back.click()
    assert t.title.text().startswith("4")
    win.resize(1300, 800)
    assert pump(lambda: t.shade.size() == win.size()) and win.rect().contains(t.card.geometry())
    win.start_tour("main")                                                    # 換另一套：舊的收掉
    assert win._tour is not t and win.domain.key == FREQ
    win._tour.stop()
    assert win._tour is None
    QtTest.QTest.qWait(10)
    assert not [w for w in win.findChildren(QtWidgets.QFrame, "tourCard") if w.isVisible()]


@gui
def test_offer_only_once(win):  # noqa: F811
    win.offer_tour()
    assert win._offer.isVisible() and win.rect().contains(win._offer.geometry())
    win._offer.b_no.click()
    win._offer = None
    win.offer_tour()
    assert win._offer is None                                                 # 按過「不用了」：不再問
    acts = [a.text() for m in win.findChildren(QtWidgets.QMenu) for a in m.actions()]
    assert "🎓 新手教學" in acts and "SHFQC+ 時域量測" in acts


@gui
def test_help_window_starts_the_tour(win):  # noqa: F811
    win.open_help()
    b = win._help.b_tour
    assert b.isVisible()
    b.menu().actions()[1].trigger()
    assert not win._help.isVisible() and win._tour.which == "wave"
    win._tour.stop()


@gui
def test_practice_in_the_help_gives_the_promised_answer(win):  # noqa: F811
    """說明「先在模擬模式練一次」：照著做，τ ≈ 0.8 µs。"""
    from labcontrol.apps.qt.help_dialog import chapters

    text = next(t for n, _title, t in chapters() if "time_domain" in n)
    assert "τ ≈ 0.8 µs" in text
    vna = _live(win)
    vna.b_center.click()
    assert pump(lambda: not vna.dirty and abs(vna.minimum_frequency() - float(vna.edits["center_freq"].text()) * 1e9) < 5e4)
    vna.mode_switch.buttons[WAVE].click()
    assert pump(lambda: _unit(vna) == "s")
    for k, v in (("record_length", "8"), ("shots", "10000")):
        vna.edits[k].setText(v)
        vna._mark(k)
    vna.apply()
    assert pump(lambda: vna.last is not None and vna.last[1][-1] > 7.9e-6)
    vna.decay.button.click()
    assert pump(lambda: vna.decay.result is not None)
    assert vna.decay.result.tau == pytest.approx(0.8e-6, rel=0.05), vna.decay.label.text()
