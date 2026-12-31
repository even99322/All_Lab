"""SHFQC+ 的輸入範圍：預設跟輸出功率一樣、改功率跟著改、比輸出低時先問（即時面板、量測方塊、開始量測）。"""
import pytest

from labcontrol.core import qa_range
from labcontrol.scheme import Block, build_catalog, compile_scheme
from labcontrol.scheme.compile import low_input, raise_input
from labcontrol.scheme.domain import TIME, adapt_template
from labcontrol.scheme.templates import load_template

from tests.test_domain_layout import gui, lab, measure, pump, win  # noqa: F401
from tests.test_wave_gui import _live


def test_same_as_output():
    assert [qa_range.match(p) for p in (-30, -12, -10, 3, 10, -47, -80)] == [-30, -10, -10, 5, 10, -45, -50]
    assert qa_range.too_low(-10, -15) and not qa_range.too_low(-10, -10) and not qa_range.too_low(-30, -20)
    assert not qa_range.too_low(-12, -13)                    # -13 在儀器上是 -10 這一級
    assert qa_range.follow(-30, -30, -10) == -10
    assert qa_range.follow(-30, -20, -10) is None            # 使用者設成不一樣的：不動


def _time_scheme(lab, **settings):  # noqa: F811
    cat = build_catalog(lab)
    s = adapt_template(load_template("02_2d"), cat, "time")
    s.ensure_graph()
    b = next(b for b in s.graph.nodes.values() if b.kind == "measure")
    b.settings = {**b.settings, **settings}
    s.sync_from_graph()
    return cat, s, b


def _compile(s, cat):
    s.sync_from_graph()
    return compile_scheme(s, cat)


def test_default_is_the_same(lab):  # noqa: F811
    cat, s, b = _time_scheme(lab)
    assert b.settings["power"] == b.settings["input_range"] == "-30 dBm"
    assert _compile(s, cat).low_inputs == []
    assert lab.parameter("SHFQC1.input_range").get() == lab.parameter("SHFQC1.power").get()
    from labcontrol.drivers.zurich.shfqc import SHFQC

    d = SHFQC("X", device="dev0001")
    assert d._s["power"] == d._s["input_range"]


def test_scheme_with_low_input_range(lab):  # noqa: F811
    cat, s, b = _time_scheme(lab, power="-10 dBm", input_range="-20 dBm")
    r = _compile(s, cat)
    (low,) = r.low_inputs
    assert (low.instrument, low.power, low.input_range, low.fixable) == ("SHFQC1", -10, -20, True)
    said = [i for i in r.issues if "輸入範圍 -20 dBm" in i.message]
    assert r.ok and [(i.level, i.block_id) for i in said] == [("warning", b.id)]     # 背景照抄主量測：只說一次
    raise_input(s, r.low_inputs)
    assert b.settings["input_range"] == "-10 dBm" and _compile(s, cat).low_inputs == []
    # 頻譜不送訊號：不用管功率
    b.traces, b.settings["input_range"] = ["SPEC"], "-50 dBm"
    assert low_input(cat.measurer("SHFQC1"), b) is None


def test_swept_power_uses_the_largest(lab):  # noqa: F811
    cat, s, b = _time_scheme(lab)
    sw = next(x for x in s.graph.nodes.values() if x.kind == "set")
    sw.target, sw.mode, sw.unit = "SHFQC1.power", "sweep", "dBm"
    sw.start, sw.stop, sw.step, sw.points, sw.interleave = -40.0, -5.0, 5.0, None, False
    r = _compile(s, cat)
    assert r.ok, r.issues
    assert [(x.power, x.input_range) for x in r.low_inputs] == [(-5, -30)]
    raise_input(s, r.low_inputs)
    assert b.settings["input_range"] == "-5 dBm" and _compile(s, cat).low_inputs == []


@pytest.fixture
def asked(monkeypatch):
    """假裝有人按對話框：asked.answer 是按哪一個。"""
    from labcontrol.apps.qt import input_range

    class Asked(list):
        answer = ""

    got = Asked()
    monkeypatch.setattr(input_range, "choose",
                        lambda _p, title, text, options: (got.append((title, text, options)), got.answer)[1])
    monkeypatch.setattr(input_range, "_kept", set())
    return got


def _type(vna, key, text):
    vna.edits[key].setText(text)
    vna._mark(key)


def _now(lab):  # noqa: F811
    return lab.parameter("SHFQC1.power").get(), lab.parameter("SHFQC1.input_range").get()


@gui
def test_live_panel_follows_and_asks(win, lab, asked):  # noqa: F811
    vna = _live(win)
    assert pump(lambda: vna._setting("input_range") == -30)
    _type(vna, "power", "-12")                               # 本來一樣：跟著改，不用問
    assert vna._setting("input_range") == -10
    vna.apply()
    assert pump(lambda: _now(lab) == (-12, -10) and not vna.dirty) and asked == []

    _type(vna, "input_range", "-30")
    vna.apply()                                              # 取消：沒有寫進儀器，表單留著
    assert len(asked) == 1 and "輸出是 -12 dBm，輸入範圍只有 -30 dBm" in asked[0][1]
    assert asked[0][2][0] == ("match", "輸入範圍改成 -10 dBm（跟輸出一樣）")
    assert vna.dirty == {"input_range"} and _now(lab) == (-12, -10)
    asked.answer = "keep"
    vna.apply()
    assert pump(lambda: _now(lab) == (-12, -30) and not vna.dirty)
    assert pump(lambda: vna.now.get("input_range") == -30)
    _type(vna, "power", "-5")                                # 自己設成不一樣的：不跟著改，再問一次
    assert vna._setting("input_range") == -30
    asked.answer = "match"
    vna.apply()
    assert pump(lambda: _now(lab) == (-5, -5)) and len(asked) == 3
    assert pump(lambda: vna._same_range)
    # 選過「照樣用」的同一組不再問
    asked.answer = ""
    _type(vna, "input_range", "-30")
    _type(vna, "power", "-12")
    vna.apply()
    assert pump(lambda: _now(lab) == (-12, -30)) and len(asked) == 3


@gui
def test_start_asks(win, lab, asked, monkeypatch):  # noqa: F811
    win.set_domain(TIME)
    started = []
    monkeypatch.setattr(win, "_check_outputs", lambda start: started.append(measure(win.doc).settings["input_range"]))
    win.start_measurement()
    assert started == ["-30 dBm"] and asked == []
    b = measure(win.doc)
    win.doc.mutate(lambda s: s.graph.nodes[b.id].settings.update(power="0 dBm"))
    win.start_measurement()                                  # 取消
    assert len(started) == 1 and len(asked) == 1
    asked.answer = "match"
    win.start_measurement()
    assert started[1:] == ["0 dBm"] and win.doc.result.low_inputs == []
    win.doc.undo()                                           # 改方案的這一步可以復原
    assert measure(win.doc).settings["input_range"] == "-30 dBm"
    asked.answer = "keep"
    win.start_measurement()
    win.start_measurement()
    assert started[2:] == ["-30 dBm"] * 2 and len(asked) == 3


@gui
def test_record_panel_and_dialog_follow(win, asked):  # noqa: F811
    from labcontrol.apps.qt.workbench.dialogs import MeasureDialog

    win.set_domain(TIME)
    b = measure(win.doc)
    rows = dict(win.flow.record.rows)
    rows[f"{b.id}.settings.power"].setValue(-10.0)
    assert measure(win.doc).settings["input_range"] == "-10 dBm"
    assert rows[f"{b.id}.settings.input_range"].value() == -10
    rows[f"{b.id}.settings.input_range"].setValue(0.0)
    rows[f"{b.id}.settings.power"].setValue(-20.0)
    assert measure(win.doc).settings["input_range"] == "0 dBm"

    d = MeasureDialog(win, win.doc, measure(win.doc))
    power, rng = d._fields["power"][1], d._fields["input_range"][1]
    power.setValue(-15.0)
    assert rng.value() == 0
    rng.setValue(-15.0)                                      # 又設成一樣的 → 之後跟著改
    power.setValue(-5.0)
    assert rng.value() == -5
    rng.setValue(-40.0)
    d.accept()                                               # 取消：對話框還開著
    assert len(asked) == 1 and d.result() == 0
    asked.answer = "match"
    d.accept()
    assert d.result() == 1 and d.result_block().settings["input_range"] == "-5 dBm"


@gui
def test_vna_dialog_is_not_asked(win, asked):  # noqa: F811
    from labcontrol.apps.qt.workbench.dialogs import MeasureDialog

    d = MeasureDialog(win, win.doc, measure(win.doc))
    d._fields["power"][1].setValue(5.0)
    d.accept()
    assert d.result() == 1 and asked == []
    assert low_input(None, Block("measure")) is None


@gui
def test_other_places_that_write_the_instrument(win, lab, asked, monkeypatch):  # noqa: F811
    """左邊「儀器參數」與儀器伺服器的控制視窗也能直接改功率。"""
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt.server.config_window import InstrumentConfigWindow

    lab.connect_all()
    ch = win.channels
    monkeypatch.setattr(ch, "_current", lambda: {"ref": "SHFQC1.power", "settable": True, "unit": "dBm", "kind": "float"})
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("-10", True))
    ch.set_selected()
    assert pump(lambda: "沒有設定" in ch.msg.text()) and _now(lab) == (-30, -30)
    asked.answer = "match"
    ch.set_selected()
    assert pump(lambda: _now(lab) == (-10, -10)) and len(asked) == 2

    w = InstrumentConfigWindow(lab, "SHFQC1")
    rows = {r.ref: r for r in w.rows}
    rng = rows["SHFQC1.input_range"]
    rng.w.setText("-40")
    asked.answer = ""
    w._write_rows([rng])
    assert "沒有寫入" in w.msg.text() and _now(lab) == (-10, -10) and len(asked) == 3
    asked.answer = "keep"
    w._write_rows([rng])
    assert pump(lambda: _now(lab) == (-10, -40))
    power = rows["SHFQC1.power"]
    power.w.setText("0")
    asked.answer = "match"
    w._write_rows([power])
    assert pump(lambda: _now(lab) == (0, 0))
    sg = rows["SHFQC1.sg1.power"]                            # SG 通道的功率跟 QA 輸入沒有關係
    sg.w.setText("5")
    n = len(asked)
    w._write_rows([sg])
    assert pump(lambda: lab.parameter("SHFQC1.sg1.power").get() == 5) and len(asked) == n
    w.close()
