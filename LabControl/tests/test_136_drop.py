"""1.0.36：從讀檔程式拖數據到 Lab Control——能不能放、放下時先取資料、標籤取代、LAB/logs/drop.log。"""
import json
import os
import time

import h5py
import numpy as np
import pytest

from labcontrol.integrations.file_settings import read_file_settings
from labcontrol.paths import DEFAULTS_DIR
from labcontrol.scheme.model import Scheme
from labcontrol.testing.fake_labber import write_labber_like

needs_qt = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")

LLV = "application/x-lablogviewer-measurement-drag"
QEL = "application/x-qel-data"


def nc_like(path, tags="LRCPAEP, LR", name="拖曳測試", own_tags=None):
    """Lab Control .nc 的樣子：根目錄 labcontrol（含方案）與 tags。"""
    sch = Scheme.load(DEFAULTS_DIR / "templates" / "02_2d.scheme.yaml")
    sch.name = name
    if own_tags is not None:
        sch.output = dict(sch.output or {}, tags=list(own_tags))
    with h5py.File(path, "w") as f:
        f.attrs["labcontrol"] = json.dumps({"experiment": {"scheme": sch.to_dict(), "output": {}}})
        f.attrs["tags"] = tags
    return path


# ---- 檔案設定：標籤位置、不加鎖 ---------------------------------------------------------------
def test_tags_from_nc_root_and_labber_group(tmp_path):
    assert read_file_settings(nc_like(tmp_path / "a.nc")).tags == ["LRCPAEP", "LR"]
    p = write_labber_like(tmp_path / "l.hdf5", [("Average Current", "A", [0.1, 0.2])], {})
    with h5py.File(p, "a") as f:                     # 真的 Labber / 讀檔程式：/Tags 群組的 Tags 屬性
        g = f.create_group("Tags")
        g.attrs["Tags"] = np.array([b"BIC", b"Good Data"])
    assert read_file_settings(p).tags == ["BIC", "Good Data"]


def test_read_while_other_program_has_file_open(tmp_path):
    """別的程式開著寫（讀檔程式寫標籤、Labber 量測中）：不加鎖讀得到。"""
    import subprocess
    import sys

    p = nc_like(tmp_path / "busy.nc")
    flag = tmp_path / "opened"
    code = (f"import h5py, time, pathlib\nf = h5py.File(r'{p}', 'a')\npathlib.Path(r'{flag}').write_text('1')\n"
            "time.sleep(6)\nf.close()\n")
    proc = subprocess.Popen([sys.executable, "-c", code])
    try:
        t0 = time.time()
        while not flag.exists() and time.time() - t0 < 20:
            time.sleep(0.05)
        assert flag.exists()
        fs = read_file_settings(p)
        assert fs.scheme is not None and fs.tags == ["LRCPAEP", "LR"]
    finally:
        proc.wait(30)


# ---- 能不能放 ---------------------------------------------------------------------------------
@pytest.fixture
def qapp():
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _md(urls=(), payload=None, text=None, llv=False):
    from PyQt6 import QtCore

    md = QtCore.QMimeData()
    if urls:
        md.setUrls([QtCore.QUrl.fromLocalFile(str(u)) for u in urls])
    if payload is not None:
        md.setData(QEL, QtCore.QByteArray(json.dumps({"items": payload}).encode("utf-8")))
    if text is not None:
        md.setText(text)
    if llv:
        md.setData(LLV, QtCore.QByteArray(b"token"))
    return md


@needs_qt
def test_reject_reasons(qapp, tmp_path):
    from labcontrol.apps.qt.platform_ui import PlatformController

    rr = PlatformController.reject_reason
    nc = nc_like(tmp_path / "a.nc")
    assert rr(_md(urls=[nc])) is None
    assert rr(_md(urls=[tmp_path / "x.lm.h5"])) is None
    assert "副檔名不支援" in rr(_md(urls=[tmp_path / "notes.txt"]))
    assert "讀檔程式找不到" in rr(_md(llv=True))                       # 讀檔程式找不到檔案時只帶內部代號
    assert rr(_md(payload=[{"path": str(nc), "name": "a.nc"}])) is None
    assert rr(_md(text=str(nc))) is None
    assert "副檔名不支援" in rr(_md(text="hello world"))
    assert rr(_md(payload=[{"catalog_id": "0123456789abcdef", "gateway": "http://hub"}])) is None


# ---- 主視窗：放下、標籤、記錄 ----------------------------------------------------------------------
@pytest.fixture
def win(station, qapp, monkeypatch):
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt.workbench import LabControlWindow

    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    w = LabControlWindow(station, Scheme("t"))
    w.show()
    qapp.processEvents()
    yield w
    w.doc.dirty = False
    w.close()
    qapp.processEvents()


def _wait(pred, sec=10):
    from PyQt6 import QtWidgets

    t0 = time.time()
    while time.time() - t0 < sec:
        QtWidgets.QApplication.processEvents()
        if pred():
            return True
        time.sleep(0.02)
    raise TimeoutError


def _log_lines():
    from labcontrol.apps.qt.drop_log import log_path

    p = log_path()
    return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


@needs_qt
def test_drop_reads_data_immediately_and_replaces_tags(win, tmp_path):
    nc = nc_like(tmp_path / "a.nc", tags="FileTag")
    win.doc.mutate(lambda s: setattr(s, "output", dict(s.output, tags=["Old"])))
    md = _md(urls=[nc], payload=[{"path": str(nc), "name": "a.nc", "tags": ["LRCPAEP", "LR"]}])
    n0 = len(_log_lines())
    win.platform.drop(md, "主視窗")
    md.clear()                                        # 放下之後資料就沒了（跨程式拖放）：照樣要成功
    del md
    _wait(lambda: win.doc.scheme.name == "拖曳測試")
    _wait(lambda: win.doc.scheme.output.get("tags") == ["LRCPAEP", "LR"])   # 拖來的標籤「取代」，不是加上去
    assert win.files.tags.text() == "LRCPAEP, LR"
    line = _log_lines()[n0:][-1]
    assert " drop 主視窗 " in line and "開成方案「拖曳測試」" in line and "tags=2" in line and "ext=.nc" in line


@needs_qt
def test_drop_without_dragged_tags_uses_file_tags_and_empty_keeps(win, tmp_path):
    nc = nc_like(tmp_path / "b.nc", tags="FileTag")
    win.platform.drop(_md(urls=[nc]), "主視窗")
    _wait(lambda: win.doc.scheme.output.get("tags") == ["FileTag"])
    none = nc_like(tmp_path / "c.nc", tags="", own_tags=["SchemeOwn"])
    win.platform.drop(_md(urls=[none], payload=[{"path": str(none), "tags": []}]), "主視窗")
    _wait(lambda: any("c.nc" in x and "開成方案" in x for x in _log_lines()))
    assert win.doc.scheme.output.get("tags") == ["SchemeOwn"]               # 沒有標籤：不動（方案自己的照舊）


@needs_qt
def test_drop_failures_are_logged(win, tmp_path, monkeypatch):
    from PyQt6 import QtWidgets

    shown = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a, **k: shown.append(a[2]))
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    bad = tmp_path / "broken.nc"
    bad.write_bytes(b"not hdf5")
    win.platform.drop(_md(urls=[bad]), "量測監控")
    _wait(lambda: shown)
    assert "讀不出 broken.nc" in shown[-1]
    assert any("drop 量測監控" in x and "broken.nc" in x and "失敗" in x for x in _log_lines())
    gone = tmp_path / "gone.nc"
    win.platform.drop(_md(urls=[gone]), "主視窗")
    _wait(lambda: len(shown) >= 2)
    assert any("gone.nc" in x and "exists=no" in x and "找不到可用的數據檔" in x for x in _log_lines())


@needs_qt
def test_enter_rejection_logged_once(win):
    from labcontrol.apps.qt import drop_log

    n0 = len(_log_lines())
    md = _md(llv=True)
    for _ in range(3):                                # 同一次拖曳經過三個元件
        drop_log.write("enter", "主視窗", "拒絕：沒有檔案路徑（讀檔程式找不到這個檔案）", md=md)
    new = _log_lines()[n0:]
    assert len(new) == 1 and "x-lablogviewer-measurement-drag" in new[0] and "path=—" in new[0]
