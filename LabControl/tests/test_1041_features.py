"""1.0.41：QR code 標示（這台是哪台、哪個網路）、手機 ON / OFF（先確認）。"""
import json
import os
import time
import urllib.error
import urllib.request

import pytest

from labcontrol.core import source_resume as sr
from labcontrol.core.grouping import GroupRamp
from labcontrol.testing.fake_scpi import fake_station

needs_qt = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")


@pytest.fixture
def st(monkeypatch):
    monkeypatch.setattr(sr, "default_rate", lambda: 2.0)               # 測試：2 A/s
    s = fake_station()
    s.connect(["DC1", "DC2"])
    for n in ("DC1", "DC2"):
        rp = s.instruments[n].channels["ch1"].ramp_policy
        rp.max_jump, rp.rate = 0.01, 10.0
    sr.forget(s, ["DC1.ch1.level", "DC2.ch1.level"])
    yield s
    s.close()


def _req(url, body=None, cookie=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(
        {"Cookie": cookie} if cookie else {})})
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _wait(pred, sec=5.0):
    t = time.time()
    while time.time() - t < sec:
        if pred():
            return True
        time.sleep(0.02)
    return False


# ---- 1. QR code 標示 -----------------------------------------------------------------------
def test_lan_interfaces_marks_recommended_first(monkeypatch):
    from labcontrol.apps.web import server

    monkeypatch.setattr(server, "lan_ips", lambda: ["10.0.0.5", "192.168.1.20"])
    monkeypatch.setattr(server, "_interface_names", lambda: {"10.0.0.5": "乙太網路", "192.168.1.20": "Wi-Fi"})
    monkeypatch.setattr(server, "default_route_ip", lambda: "192.168.1.20")
    got = server.lan_interfaces()
    assert [d["ip"] for d in got] == ["192.168.1.20", "10.0.0.5"]            # 建議的排第一個
    assert got[0] == {"ip": "192.168.1.20", "name": "Wi-Fi", "recommended": True}
    assert got[1]["recommended"] is False
    monkeypatch.setattr(server, "lan_ips", lambda: ["10.0.0.5"])                # 只有一個：不用標建議
    assert server.lan_interfaces()[0]["recommended"] is False


def test_node_display_name(monkeypatch):
    from labcontrol.core import nodes

    monkeypatch.setenv("LAB_CONTROL_NODE_NAME", "LAB-2")
    assert nodes.display_name() == "LAB-2"                                       # 原本的大小寫
    monkeypatch.delenv("LAB_CONTROL_NODE_NAME")
    monkeypatch.setattr(nodes, "_node_state", lambda: {})
    import labcontrol.settings as S

    monkeypatch.setattr(S, "setting", lambda k, d=None: {"lab_node_self": "LAB-1"}.get(k, d))
    assert nodes.display_name() == "LAB-1"


@needs_qt
def test_phone_dialog_labels(st):
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt.live.phone_dialog import PhoneDialog, _iface_label

    class Srv:
        port = 5000

        def url(self, ip):
            return f"http://{ip}:5000/?k=x"
    d = PhoneDialog(Srv(), [{"ip": "192.168.1.20", "name": "Wi-Fi", "recommended": True},
                            {"ip": "10.0.0.5", "name": "乙太網路", "recommended": False}], ["DC1"], node="LAB-2")
    assert d.windowTitle() == "📱 手機控制 — LAB-2"
    assert d.labels[0].startswith("⭐ 建議掃這個：Wi-Fi") and "LAB-2 · 192.168.1.20" in d.labels[0]
    assert d.labels[1].startswith("有線網路（乙太網路）")
    texts = " ".join(w.text() for w in d.findChildren(QtWidgets.QLabel))
    assert "這台電腦：LAB-2" in texts and "不能開 / 關" not in texts
    d2 = PhoneDialog(Srv(), ["10.0.0.5"], [], node="")                           # 舊呼叫方式（只有 IP）也可以
    assert "還沒設定量測電腦名稱" in " ".join(w.text() for w in d2.findChildren(QtWidgets.QLabel))
    assert _iface_label("en0") == "en0" and _iface_label("") == ""
    d.close()
    d2.close()


# ---- 3. 手機 ON / OFF ----------------------------------------------------------------------
def test_phone_power_off_on_and_busy(st):
    from labcontrol.apps.web.server import PanelServer

    srv = PanelServer(st, host="127.0.0.1", port=0, token="tok").start()
    ck = "lc_k=tok"
    base = f"http://127.0.0.1:{srv.port}"
    try:
        code, html = _req(base + "/?k=tok")
        assert code == 200 and "askPower('DC1', 'off')" in html and "powerModal" in html
        assert _req(base + "/api/power", {"dc_id": "DC1", "action": "off"})[0] == 403          # 沒有隨機碼
        assert _req(base + "/api/power", {"dc_id": "DC9", "action": "off"}, ck)[0] == 404
        assert _req(base + "/api/power", {"dc_id": "DC1", "action": "x"}, ck)[0] == 400
        level = st.instruments["DC1"].channels["ch1"].get_level()
        assert level != 0 and st.instruments["DC1"].transport.s["out"]
        code, body = _req(base + "/api/power", {"dc_id": "DC1", "action": "off"}, ck)
        assert code == 200, body
        j = GroupRamp.jobs[json.loads(body)["job"]]
        assert _wait(lambda: j.done)
        assert not st.instruments["DC1"].transport.s["out"]                          # 降到 0 後關閉輸出
        state = json.loads(_req(base + "/api/power_state", cookie=ck)[1])
        assert abs(state["remembered"]["DC1"]["level"] - level) < 1e-9 and state["rate_a_s"] == 2.0
        assert state["busy"] == {"DC1": False, "DC2": False}
        code, body = _req(base + "/api/power", {"dc_id": "DC1", "action": "on"}, ck)    # 升回上次的值
        assert code == 200, body
        j = GroupRamp.jobs[json.loads(body)["job"]]
        assert _wait(lambda: j.done)
        assert st.instruments["DC1"].transport.s["out"]
        assert abs(st.instruments["DC1"].channels["ch1"].get_level() - level) < 1e-9
        with st.lease("run-x", ["DC2"]):                                            # 量測使用中：不能開關
            assert json.loads(_req(base + "/api/power_state", cookie=ck)[1])["busy"]["DC2"] is True
            assert _req(base + "/api/power", {"dc_id": "DC2", "action": "off"}, ck)[0] == 409
    finally:
        srv.stop()


# ---- 2. 開始量測時以流程圖為主：一定比對、只寫訊息、沒指定的項目寫出沿用值；背景量測不再比對 ----------
def _start_vna(st, setup, verify=True):
    import threading

    from labcontrol.measure.procedure import RunContext
    from labcontrol.measure.procedures import TraceSweep

    p = TraceSweep(st, {"readouts": [{"ref": "VNA1", "trace": "S21"}]}, setup=setup)
    p.verify_setup = verify
    logs = []
    st.bus.subscribe("log", lambda t, m: logs.append(str(m)))
    p.setup(RunContext(st, "r1", threading.Event()))
    return " ".join(logs)


@pytest.fixture
def vst():
    s = fake_station()
    s.connect(["VNA1"])
    yield s
    s.close()


def test_start_check_reports_same_and_not_given(vst):
    full = {"start_freq": "5.0198 GHz", "stop_freq": "5.0298 GHz", "points": 2001, "if_bw": "10 kHz",
            "power": "-10 dBm", "averages": 4}
    _start_vna(vst, {"VNA1": full})
    msg = _start_vna(vst, {"VNA1": full})
    assert "儀器設定跟流程圖一樣" in msg and "沿用儀器目前的值" not in msg
    t = vst.instruments["VNA1"].transport
    t.s.update(aver=False, count=1)                                   # go to local 關掉平均
    msg = _start_vna(vst, {"VNA1": {"points": 501}})                    # 流程圖只指定點數
    assert "點數 2001 → 501" in msg and "跟流程圖不同" in msg
    assert "流程圖沒指定的項目沿用儀器目前的值" in msg and "平均 關" in msg and "功率 -10 dBm" in msg
    assert "點數" not in msg.split("沿用儀器目前的值")[1]                # 有指定的不列在「沿用」裡
    assert t.s["points"] == 501 and t.s["aver"] is False                # 沒指定的不動


def test_background_run_does_not_check_again(vst):
    t = vst.instruments["VNA1"].transport
    t.s.update(points=501)
    msg = _start_vna(vst, {"VNA1": {"points": 2001}}, verify=False)
    assert t.s["points"] == 2001 and "流程圖" not in msg                # 照樣套用，但不比對、不寫訊息


# ---- 4. 依照星號產生組合（A：只看目前這個點）--------------------------------------------------
@needs_qt
def test_qc_combinations_from_stars(monkeypatch):
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt.workbench.qc_window import QCWindow
    from tests.test_qc_combinations import _fake_ds

    ds = _fake_ds()
    w = QCWindow(ds, final=False, name_planner=lambda plan: ([f"A_{k}" for k in range(len(plan.rows))], []))
    try:
        w.adv.setChecked(True)
        w.points.setCurrentRow(0)
        rec = w.current_record()
        msgs = []
        monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: msgs.append(a[2]))
        w.add_from_stars()                                                # 還沒打星號 → 提示、不新增
        assert not w.plan.rows and msgs and "打星號" in msgs[0]
        w.stars[id(rec)] |= {1, 3}
        w.refresh_traces()
        assert w.b_from_stars.text() == "依星號產生組合（2 筆）"
        w.add_from_stars()
        assert len(w.plan.rows) == 2 and [r[rec.index] for r in w.plan.rows] == [1, 3]
        other = [r for r in w.records if r is not rec][0]
        assert w.plan.rows[0][other.index] == w.plan.rows[1][other.index]          # 其他點沿用同一筆
        w.add_from_stars()                                                # 再按一次：已經在清單裡，不重複
        assert len(w.plan.rows) == 2
    finally:
        w._emitted = True
        w.close()


# ---- 5. 排錯模式（平常關著）-----------------------------------------------------------------
def test_extra_source_ports_logic():
    from labcontrol.measure.troubleshoot import extra_source_ports, source_port

    assert source_port("S31") == 1 and source_port("S42") == 2 and source_port("A1") is None
    cat = {"S31": ["Trc8", "Trc9"], "S42": ["Trc3"], "S11": ["Trc1"], "S21": ["Trc2"]}
    assert extra_source_ports(cat, {"S31"}) == {2: ["Trc3=S42"]}          # S11 / S21 也是 port 1 打：不算多
    assert extra_source_ports(cat, {"S31", "S42"}) == {}
    assert extra_source_ports({"S12": ["T"]}, {"S21"}) == {2: ["T=S12"]}


def test_unselected_receive_ports_logic():
    from labcontrol.measure.troubleshoot import unselected_receive_ports

    cat = {"S31": ["Trc8"], "S43": ["Trc5"], "S11": ["Trc1"], "S13": ["Trc2"]}
    assert unselected_receive_ports(cat, {"S31"}) == {4: ["Trc5=S43"]}        # port 1、3 是量測選到的
    assert unselected_receive_ports(cat, {"S31", "S43"}) == {}


def _ts_run(st, n_points=8, settle=0.0):
    import tempfile

    from labcontrol.scheme import build_catalog
    from labcontrol.scheme.compile import compile_scheme
    from labcontrol.scheme.model import Block, Scheme

    vs = {"start_freq": "5.0198 GHz", "stop_freq": "5.0298 GHz", "points": 101, "if_bw": "10 kHz"}
    b = Block("set", target="DC1", mode="sweep", start=0, stop=0.05 * (n_points - 1), step=0.05, unit="mA",
              settle=settle)
    b.children = [Block("measure", instrument="VNA1", traces=["S21"], settings=vs)]
    r = compile_scheme(Scheme("t", blocks=[b, Block("save", file_name="d.nc", formats=["netcdf"])]),
                       build_catalog(st))
    assert r.ok, [i.message for i in r.issues]
    exp = r.experiment(st)
    out = exp.plan_output(root=tempfile.mkdtemp())
    return exp.create_runner(out).run()


def test_troubleshoot_off_by_default_does_nothing():
    st = fake_station()
    st.connect(list(st.instruments))
    msgs = []
    st.bus.subscribe("log", lambda t, m: msgs.append(str(m)))
    ds = _ts_run(st, n_points=3)
    assert "troubleshoot" not in ds.metadata and not [m for m in msgs if "🩺" in m]


def test_troubleshoot_reports_extra_port_slow_point_and_metadata(monkeypatch):
    import labcontrol.measure.troubleshoot as T

    monkeypatch.setattr(T, "enabled", lambda: True)
    st = fake_station()
    st.connect(list(st.instruments))
    vna = st.instruments["VNA1"]
    vna.transport.catalog.append(("Trc3", "S42"))                        # 別人留下的 S42：port 2 也要打訊號
    vna.transport.catalog.append(("Trc5", "S32"))                        # port 3 在接收，但量測沒選 port 3
    msgs = []
    st.bus.subscribe("log", lambda t, m: msgs.append(str(m)))
    orig = vna._sweep_once
    calls = {"n": 0}

    def slow_once():
        calls["n"] += 1
        if calls["n"] == 7:                                              # 第 7 點特別慢
            time.sleep(0.8)
        return orig()
    monkeypatch.setattr(vna, "_sweep_once", slow_once)
    ds = _ts_run(st, n_points=8)
    text = "\n".join(msgs)
    assert "排錯模式" in text and "多開了非量測 port" in text and "Trc3=S42" in text
    assert "有量測沒選到的 port 在接收：port 3（Trc5=S32）" in text and "程式不會幫你關" in text
    assert ("Trc3", "S42") in vna.transport.catalog                       # 只告知，不刪 trace
    assert "第 7 點花了" in text and "VNA 掃描（等儀器掃完）" in text.split("第 7 點花了")[1].split("\n")[0]
    meta = ds.metadata["troubleshoot"]
    assert len(meta["points"]) == 8 and meta["columns"][-1] == "合計"
    assert any("S42" in w for w in meta["warnings"])
    tot = meta["average"]["合計"]
    assert abs(tot - sum(v for k, v in meta["average"].items() if k != "合計")) < 0.01   # 各段加起來 = 合計


def test_troubleshoot_flags_bad_data(monkeypatch):
    import numpy as np

    import labcontrol.measure.troubleshoot as T

    monkeypatch.setattr(T, "enabled", lambda: True)
    st = fake_station()
    st.connect(list(st.instruments))
    vna = st.instruments["VNA1"]
    monkeypatch.setattr(vna, "_read_sdata", lambda t: np.zeros(101, complex))
    msgs = []
    st.bus.subscribe("log", lambda t, m: msgs.append(str(m)))
    _ts_run(st, n_points=3)
    bad = [m for m in msgs if "整條都是 0" in m]
    assert len(bad) == 1                                                   # 同一個通道只提示一次


def test_sim_vna_extra_traces_for_troubleshoot():
    from labcontrol.core.station import Station

    st = Station({"instruments": {"VNA1": {"driver": "sim.vna", "extra_traces": ["S42"]}}}, simulate=True)
    st.connect(["VNA1"])
    info = st.instruments["VNA1"].troubleshoot_info()
    assert info["catalog"] == {"S42": ["Trc9"]} and info["sweep_time"] is not None
    st.close()


# ---- 5 / 6. 設定 ▾ 裡的「🧪 模擬模式」「🩺 排錯模式」-----------------------------------------------
@needs_qt
def test_settings_menu_toggles_save(tmp_path, monkeypatch):
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt.workbench import LabControlWindow
    from labcontrol.core.station import Station
    from labcontrol.settings import Settings, reload, setting
    from tests.conftest import SIM_LAB

    path = tmp_path / "settings.yaml"
    path.write_text("app:\n  simulate: false\n", encoding="utf-8")
    reload(path)
    st = Station(SIM_LAB)
    w = LabControlWindow(st, None, root=str(tmp_path / "data"))
    try:
        assert w.act_ts.isChecked() is False and w.act_sim.isChecked() is True   # SIM_LAB = 模擬模式
        assert w.act_sounds.objectName() == "actSounds" and callable(w.open_sounds)   # 🔔 提示音…
        w.act_ts.setChecked(True)
        assert setting("measure.troubleshoot") is True
        assert Settings.load(path).get("measure.troubleshoot") is True          # 存進 settings.yaml
        boxes = []
        monkeypatch.setattr(QtWidgets.QMessageBox, "exec", lambda self: boxes.append(self.text()) or 0)
        w.act_sim.setChecked(False)                                              # 切到實機：存檔並問要不要重開
        assert Settings.load(path).get("app.simulate") is False and boxes and "連接實際儀器" in boxes[-1]
        n = len(boxes)
        w.act_sim.setChecked(True)                                               # 切回目前的模式：不用重開
        assert Settings.load(path).get("app.simulate") is True and len(boxes) == n
    finally:
        w.doc.dirty = False
        w.close()
        st.close()
        reload()


# ---- 7. 新提示音（音檔） ------------------------------------------------------------------
def test_sound_files_registered_and_playable(monkeypatch):
    import wave

    from labcontrol.apps.qt import sound
    from labcontrol.measure.conditions import SOUNDS, TriggerSpec

    assert set(sound.FILES) <= set(SOUNDS)
    for style in sound.FILES:
        p = sound.sound_file(style)
        assert p is not None, style
        with wave.open(str(p)) as w:
            assert w.getnframes() > 0
    assert sound.sound_file("chime") is None

    # 觸發條件可以存 / 讀音檔樣式（不認得的樣式會被擋）
    base = {"action": "manual", "conditions": [{"channel": "S21", "quantity": "db", "where": "any", "op": ">",
                                                "value": "-20 dB"}]}
    for k in sound.FILES:
        t = TriggerSpec.from_config({**base, "sound_style": k})
        assert TriggerSpec.from_config(t.to_config()).sound_style == k

    # 播放：用背景執行緒照順序叫播放程式，不卡介面
    calls = []
    monkeypatch.setattr(sound.sys, "platform", "darwin")
    monkeypatch.setattr(sound.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(sound.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    monkeypatch.setattr(sound, "GAP_S", 0)
    started = []
    real_thread = sound.threading.Thread

    def fake_thread(target, args, **kw):
        started.append(1)
        t = real_thread(target=target, args=args, **kw)
        return t

    monkeypatch.setattr(sound.threading, "Thread", fake_thread)
    sound.play("double_beep", 2)
    import time
    for _ in range(50):
        if len(calls) == 2:
            break
        time.sleep(0.02)
    assert started and len(calls) == 2
    assert calls[0][0] == "afplay" and calls[0][-1].endswith("05-double-beep.wav")


def test_trigger_dialog_lists_new_sounds():
    from labcontrol.apps.qt import trigger_dialog
    from labcontrol.measure.conditions import SOUNDS

    assert "雙嗶聲" in SOUNDS.values() and "電子警報（1.8 秒）" in SOUNDS.values()
    assert "taiwan_alert" not in SOUNDS
    from labcontrol.apps.qt import sound

    assert [k for k, _t in sound.all_sounds()][:len(SOUNDS)] == list(SOUNDS)
    assert trigger_dialog.TriggerDialog is not None


# ---- 8. 模擬模式不存檔 --------------------------------------------------------------------
def test_simulate_does_not_save_data(tmp_path, monkeypatch):
    import labcontrol.measure.experiment as em
    from tests.test_107 import _scheme
    from tests.test_102 import _station
    from labcontrol.scheme import build_catalog
    from labcontrol.scheme.compile import compile_scheme

    real = em.setting
    monkeypatch.setattr(em, "setting", lambda k, d=None: False if k == "data.save_when_simulated" else real(k, d))
    st = _station()
    assert st.simulate
    logs = []
    st.bus.subscribe("log", lambda topic, p: logs.append(p.get("message")))
    r = compile_scheme(_scheme(points=2), build_catalog(st))
    exp = r.experiment(st)
    assert not exp.saves_data()
    out = exp.plan_output(root=str(tmp_path))
    ds = exp.create_runner(out).run()
    assert len(ds) == 2                                          # 照常量測、有數據
    assert exp.export(ds, out) == []
    assert exp.export_combinations(ds, out, None) == []
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]  # 一個檔都沒寫
    assert any("模擬模式：數據不存檔" in str(m) for m in logs)

    # 實機（或 save_when_simulated: true）照常存
    monkeypatch.setattr(em, "setting", real)
    assert exp.saves_data()
    st.close()


# ---- 9. 匯入自己的提示音（WAV） ------------------------------------------------------------
def _wav(path, seconds=0.1):
    import wave

    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x10" * int(8000 * seconds))
    return path


@pytest.fixture
def sound_home(tmp_path, monkeypatch):
    from labcontrol.apps.qt import sound

    d = tmp_path / "LAB" / "sounds"
    monkeypatch.setattr(sound, "user_dir", lambda: d)
    return d


def test_import_rename_delete_user_sound(tmp_path, sound_home):
    from labcontrol.apps.qt import sound
    from labcontrol.measure.conditions import TriggerSpec

    src = _wav(tmp_path / "我的 警報.wav")
    st = sound.import_sound(src)
    assert st == "user:我的 警報.wav" and (sound_home / "我的 警報.wav").is_file()
    src.unlink()                                                  # 原檔刪掉也還在
    assert sound.sound_file(st) is not None
    st2 = sound.import_sound(_wav(tmp_path / "我的 警報.wav"))   # 同名 → _2
    assert st2 == "user:我的 警報_2.wav"
    assert ("user:我的 警報.wav", "🎵 我的 警報") in sound.all_sounds()

    for bad, msg in ((tmp_path / "a.mp3", "WAV"), (tmp_path / "b.wav", "讀不了")):
        bad.write_bytes(b"not audio")
        with pytest.raises(sound.SoundImportError, match=msg):
            sound.import_sound(bad)

    base = {"action": "manual", "conditions": [{"channel": "S21", "quantity": "db", "where": "any", "op": ">",
                                                "value": "-20 dB"}]}
    t = TriggerSpec.from_config({**base, "sound_style": st})
    assert TriggerSpec.from_config(t.to_config()).sound_style == st

    new = sound.rename_sound(st, "短/嗶")                          # 不能有路徑字元
    assert new == "user:短_嗶.wav" and sound.sound_file(st) is None and sound.sound_file(new) is not None
    sound.delete_sound(new)
    assert sound.sound_file(new) is None
    with pytest.raises(sound.SoundImportError):
        sound.delete_sound("chime")                               # 內建的不能刪
    assert sound.sound_file("user:../../etc/passwd") is None      # 只認 LAB/sounds/ 裡的檔名


def test_missing_user_sound_falls_back_to_system(monkeypatch, sound_home):
    from labcontrol.apps.qt import sound

    beeps = []
    monkeypatch.setattr(sound.sys, "platform", "darwin")
    monkeypatch.setattr(sound.QtCore.QTimer, "singleShot", lambda ms, fn: beeps.append(ms))
    sound.play("user:不見了.wav", 2)
    assert beeps == [0, 400]


def test_trigger_dialog_import_and_delete(tmp_path, sound_home, monkeypatch):
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt.trigger_dialog import TriggerDialog

    cfg = {"action": "manual", "sound": True, "sound_style": "user:舊的.wav",
           "conditions": [{"channel": "S21", "quantity": "db", "where": "any", "op": ">", "value": "-20 dB"}]}
    d = TriggerDialog(cfg, ["S21"])
    assert "找不到：舊的" in d.sound_style.currentText()              # 被刪的音檔：設定留著、標出來
    assert not d.b_del_sound.isEnabled()
    src = _wav(tmp_path / "beep1.wav")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a, **k: (str(src), ""))
    d._import_sound()
    assert d.sound_style.currentData() == "user:beep1.wav" and d.sound_style.currentText() == "🎵 beep1"
    assert d.b_del_sound.isEnabled()
    assert d.config()["sound_style"] == "user:beep1.wav"
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    d._delete_sound()
    assert not (sound_home / "beep1.wav").exists() and d.sound_style.currentData() == "chime"
    d.close()


def test_sound_manager_dialog(tmp_path, sound_home, monkeypatch):
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt.sound_dialog import SoundManager

    dlg = SoundManager()
    n0 = dlg.list.count()
    assert not dlg.b_delete.isEnabled() and "（內建）" in dlg.list.item(0).text()
    files = [str(_wav(tmp_path / "a1.wav")), str(_wav(tmp_path / "a2.wav"))]
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileNames", lambda *a, **k: (files, ""))
    dlg._import()
    assert dlg.list.count() == n0 + 2 and dlg.current() == "user:a2.wav" and dlg.b_delete.isEnabled()
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("鬧鐘", True))
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: None)
    dlg._rename()
    assert dlg.current() == "user:鬧鐘.wav" and (sound_home / "鬧鐘.wav").is_file()
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        lambda *a, **k: QtWidgets.QMessageBox.StandardButton.No)
    dlg._delete()
    assert (sound_home / "鬧鐘.wav").is_file()                     # 按「否」不刪
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    dlg._delete()
    assert not (sound_home / "鬧鐘.wav").exists() and dlg.list.count() == n0 + 1
    dlg.close()


# ---- 10. Solara 每個時段的辨識度 ----------------------------------------------------------
def test_solara_contrast_every_quarter_hour():
    from labcontrol.apps.qt.solara import colors as C
    from labcontrol.apps.qt.solara.light import state_at
    from labcontrol.apps.qt.theme import DARK, LIGHT

    text = [("text", "window"), ("text", "panel"), ("text", "base"), ("text", "button"), ("muted", "window"),
            ("muted", "panel"), ("text2", "panel"), ("plot_fg", "plot_bg"), ("node_text", "node")]
    ui = [("accent", "window"), ("curve", "plot_bg"), ("ok", "plot_bg"), ("warn", "plot_bg"), ("err", "plot_bg"),
          ("orange", "plot_bg")]
    tok_text = [("text", "bg"), ("text", "surface"), ("text", "surface2"), ("text", "input"), ("muted", "bg"),
                ("muted", "surface"), ("muted", "input")]
    for q in range(96):
        p = state_at(q / 4).palette
        c = C.theme_colors(p, LIGHT, DARK)
        t = C.style_tokens(p, LIGHT, DARK)
        for a, b in text:
            assert C.contrast(c[a], c[b]) >= 4.49, (q / 4, a, b)
        for a, b in ui:
            assert C.contrast(c[a], c[b]) >= 2.99, (q / 4, a, b)
        for a, b in tok_text:
            assert C.contrast(t[a], t[b]) >= 4.49, (q / 4, a, b)
        assert C.contrast(t["accent"], t["bg"]) >= 2.99


def test_qc_plots_follow_solara_background(tmp_path):
    from PyQt6 import QtGui, QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.solara.colors import contrast
    from labcontrol.apps.qt.workbench.qc_window import QCWindow
    from tests.test_qc_combinations import _fake_ds

    theme.apply(app, mode="solar", style_name="solara")
    eng = theme._solara_engine()
    w = QCWindow(_fake_ds(), final=False)
    w.show()
    w.points.setCurrentRow(0)
    try:
        for h in (3.0, 6.25, 12.0, 18.75):
            eng.simulate(h)
            app.processEvents()
            bg = QtGui.QColor(theme.c("plot_bg")).name().upper()
            for pw in (w.plot_mag, w.plot_phase, w.plot_iq):
                assert pw.backgroundBrush().color().name().upper() == bg, h
            pen = w.curve_mag.opts["pen"].color().name()
            assert contrast(pen, bg) >= 2.99, (h, pen, bg)          # 黃色曲線在亮背景也看得清楚
    finally:
        eng.simulate(None)
        theme.apply(app, mode="light", style_name="classic")
        w.close()
