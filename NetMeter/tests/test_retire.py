"""1.0.13：裝了桌面版的電腦，單獨的流量監看自己移除（代讀電腦、桌面版裡面的監看不移除）。"""
from __future__ import annotations

import threading
from pathlib import Path

from netmeter import install, retire


class FakeAgent:
    def __init__(self, agent="", collect=None):
        self.info = {"agent": agent} if agent else {}
        self.collect = collect or {}
        self.stop = threading.Event()


def _exe(tmp_path, user="someone"):
    p = tmp_path / "Users" / user / "AppData" / "Local" / "Programs" / "QELApp" / "QELApp.exe"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"MZ")
    return p


def test_finds_the_desktop_app_of_any_user(tmp_path, monkeypatch):
    monkeypatch.delenv("QEL_QELAPP_EXE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "nobody"))
    users = tmp_path / "Users"
    assert retire.qelapp_exe([]) is None
    exe = _exe(tmp_path)
    assert retire.qelapp_exe([users / "x", users / "someone"]) == exe


def test_retires_when_the_desktop_app_is_installed(tmp_path, monkeypatch):
    exe = _exe(tmp_path)
    monkeypatch.setenv("QEL_QELAPP_EXE", str(exe))
    calls = []
    monkeypatch.setattr(install, "_schtasks", lambda *a: calls.append(("schtasks",) + a))
    monkeypatch.setattr(install, "disable_autostart", lambda: calls.append(("autostart",)))
    monkeypatch.setattr(install, "firewall_rule", lambda on, port=47680: calls.append(("fw", on)))
    app = tmp_path / "Program Files" / "QELNetMeter"
    app.mkdir(parents=True)
    (app / "QELNetMeter.exe").write_bytes(b"MZ")
    (app / "unins000.exe").write_bytes(b"MZ")
    ran = []
    ag = FakeAgent()
    how = retire.retire(exe, ag.stop.set, run=ran.append, as_system=True, exe=app / "QELNetMeter.exe")
    assert how == "uninstall" and ag.stop.is_set()
    assert ("schtasks", "/Delete", "/TN", install.TASK, "/F") in calls and ("fw", False) in calls
    assert not any("/End" in c for c in calls)                 # /End 會連自己一起關掉
    assert "unins000.exe" in ran[0][-1] and "/VERYSILENT" in ran[0][-1]
    ag2 = FakeAgent()
    assert retire.retire(exe, ag2.stop.set, run=ran.append, as_system=False) == "stopped" and len(ran) == 1


def test_retirer_skips_collectors_and_the_desktop_apps_own_monitor(tmp_path, monkeypatch):
    exe = _exe(tmp_path)
    monkeypatch.setenv("QEL_QELAPP_EXE", str(exe))
    done = []

    def do(found, stop):
        done.append(found)
        stop()
        return "uninstall"

    assert retire.Retirer(FakeAgent(agent="qelapp"), do=do).check() == ""
    assert retire.Retirer(FakeAgent(collect={"host": "192.0.2.1"}), do=do).check() == ""
    assert retire.Retirer(FakeAgent(), find=lambda: None, do=do).check() == "" and not done
    ag = FakeAgent()
    r = retire.Retirer(ag, do=do)
    assert r.check() == "uninstall" and done == [Path(exe)] and ag.stop.is_set()
    assert r.check() == ""                                    # 只做一次
    monkeypatch.setenv("QEL_NETMETER_RETIRE", "0")
    assert retire.Retirer(FakeAgent(), do=do).check() == ""
