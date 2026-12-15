"""不用 Qt 的部分：通道選擇與切換、量測結束偵測、更新判斷、登入資料、設定。"""
from __future__ import annotations

import pytest

from qelapp import update as upd
from qelapp.channels import FAIL_LIMIT, ChannelManager
from qelapp.config import DEFAULT_CHANNELS, Settings
from qelapp.hub import HubError
from qelapp.secret import LoginStore, seal, unseal
from qelapp.watch import MeasureWatcher, fmt_dur

CH = [{"key": "lan", "name": "實驗室內網", "url": "http://lan"}, {"key": "vpn", "name": "VPN", "url": "http://vpn"}]


class Net:
    def __init__(self, **up):
        self.up = dict(up)
        self.calls = []

    def __call__(self, url, timeout):
        self.calls.append(url)
        if self.up.get(url.split("//")[1]):
            return {"version": "1.0.51", "ms": 3.0}
        raise HubError(0, "timed out")


def test_start_prefers_lan_then_vpn():
    net = Net(lan=True, vpn=True)
    cm = ChannelManager(CH, ping=net)
    assert cm.start().new == "lan" and cm.base == "http://lan" and cm.name() == "實驗室內網"
    net2 = Net(lan=False, vpn=True)
    cm2 = ChannelManager(CH, ping=net2)
    assert cm2.start().new == "vpn"
    cm3 = ChannelManager(CH, ping=Net())
    assert cm3.start().new is None and cm3.base == "" and cm3.name() == "離線"
    assert "實驗室內網：✗" in cm3.describe()


def test_failover_after_limit_and_back_only_on_request():
    net = Net(lan=True, vpn=True)
    cm = ChannelManager(CH, ping=net)
    cm.start()
    net.up["lan"] = False
    for _ in range(FAIL_LIMIT - 1):
        assert cm.check() is None and cm.current == "lan"          # 偶爾一次連不上不切換
    ch = cm.check()
    assert ch.old == "lan" and ch.new == "vpn" and ch.reason == "lost" and cm.base == "http://vpn"
    # 330 回來了：不自動切回（會重新載入網頁），只提示
    net.up["lan"] = True
    assert cm.check() is None and cm.current == "vpn" and cm.better == "lan"
    ch = cm.switch("lan")
    assert ch.new == "lan" and cm.better is None
    # 兩條都斷 → 離線；之後恢復 → 自動接上
    net.up.update(lan=False, vpn=False)
    for _ in range(FAIL_LIMIT):
        ch = cm.check()
    assert ch.new is None and cm.current is None
    net.up["vpn"] = True
    ch = cm.check()
    assert ch.new == "vpn"


def test_fixed_channel_and_switch_errors():
    net = Net(lan=True, vpn=True)
    cm = ChannelManager(CH, prefer="vpn", ping=net)
    assert cm.start().new == "vpn" and cm.order() == ["vpn"]
    net.up["vpn"] = False
    for _ in range(FAIL_LIMIT):
        ch = cm.check()
    assert ch.new is None                                           # 固定 VPN：不換到 330
    cm.set_prefer("bogus")
    assert cm.prefer == "auto"
    with pytest.raises(HubError):
        cm.switch("vpn")
    assert cm.hosts() == ["lan", "vpn"]


def test_watcher_reports_running_to_ended_only():
    w = MeasureWatcher()

    def summary(**st):
        return {"stations": [{"name": k, "run": v} for k, v in st.items()]}
    assert w.feed(summary(**{"LAB-1": {"name": "2D", "state": "finished"}})) == []        # 第一次只記下
    assert w.feed(summary(**{"LAB-1": {"name": "2D", "state": "finished"}})) == []
    assert w.feed(summary(**{"LAB-1": {"name": "flux", "state": "running"}, "LAB-2": None})) == []
    ev = w.feed(summary(**{"LAB-1": {"name": "flux", "state": "failed", "elapsed": 3725}}))
    assert len(ev) == 1 and ev[0]["title"] == "❌ 量測失敗" and ev[0]["body"] == "LAB-1：flux，1 小時 2 分"
    assert w.feed(summary(**{"LAB-1": {"name": "flux", "state": "failed"}})) == []
    w.feed(summary(**{"LAB-2": {"name": "s", "state": "paused"}}))
    assert w.feed(summary(**{"LAB-2": {"name": "s", "state": "aborted"}}))[0]["title"] == "⏹ 量測已停止"
    assert fmt_dur(65) == "1 分 5 秒" and fmt_dur(None) == "" and fmt_dur(9) == "9 秒"


def test_update_decision():
    assert upd.newer("0.1.10", "0.1.9") and not upd.newer("0.1.0", "0.1.0") and not upd.newer("", "0.1.0")
    app = {"version": "0.2.0", "installer_version": "0.2.0", "notes": "新功能",
           "downloads": [{"name": "QELApp_v0.2.0_windows-setup.exe", "version": "0.2.0", "platform": "windows",
                          "url": "/get/qelapp/0.2.0/QELApp_v0.2.0_windows-setup.exe", "sha256": "ab"},
                         {"name": "QELApp_v0.2.0_macos-arm64.dmg", "version": "0.2.0", "platform": "macos",
                          "arch": "arm64"},
                         {"name": "QELApp_v0.2.0_macos-x86_64.dmg", "version": "0.2.0", "platform": "macos",
                          "arch": "x86_64"}]}
    assert upd.pick_download(app, "windows")["name"].endswith("windows-setup.exe")
    assert upd.pick_download(app, "macos", "arm64")["arch"] == "arm64"
    assert upd.pick_download(app, "macos", "x86_64")["arch"] == "x86_64"
    assert upd.pick_download(app, "linux") is None

    class Cl:
        def __init__(self, r):
            self.r = r

        def app_info(self, app_id, version):
            assert app_id == "qelapp"
            if isinstance(self.r, Exception):
                raise self.r
            return self.r
    info = upd.check(Cl({"changed": True, "app": app}), "0.1.0", "windows")
    assert info["version"] == "0.2.0" and info["notes"] == "新功能" and info["file"]["platform"] == "windows"
    assert upd.check(Cl({"app": app}), "0.2.0", "windows") is None                    # 已經是最新
    assert upd.check(Cl({"app": dict(app, downloads=[])}), "0.1.0", "windows") is None
    assert upd.check(Cl(HubError(404, "沒有這個程式")), "0.1.0", "windows") is None    # Hub 還沒登記


def test_login_store_and_settings(tmp_path, monkeypatch):
    assert unseal(seal("abc 中文")) == "abc 中文" and unseal("garbage") is None
    st = LoginStore(tmp_path / "login.json")
    assert st.load() == {}
    st.save({"username": "alice", "display_name": "Alice", "owner": False, "secret": "x"}, "u_tok",
             {"http://pl": "sess"})
    raw = (tmp_path / "login.json").read_text(encoding="utf-8")
    assert "secret" not in raw
    d = st.load()
    assert d["token"] == "u_tok" and d["paperlib"] == {"http://pl": "sess"} and d["user"]["username"] == "alice"
    st.clear()
    assert st.load() == {}
    s = Settings(tmp_path / "s.json")
    assert [c["url"] for c in s["channels"]] == [c["url"] for c in DEFAULT_CHANNELS]
    s["channels"] = [{"key": "lan", "name": "330", "url": "10.0.0.2:8765/"}]
    s["prefer"] = "lan"
    s.save()
    s2 = Settings(tmp_path / "s.json")
    assert s2["channels"][0]["url"] == "http://10.0.0.2:8765" and s2["prefer"] == "lan"
    s2["channels"] = [{"key": "lan", "name": "330 內網", "url": "http://10.0.0.2:8765"}]   # 0.1.0 存的名稱
    s2.save()
    assert Settings(tmp_path / "s.json")["channels"][0]["name"] == "實驗室內網"
    monkeypatch.setenv("QELAPP_HUBS", "http://a:1, http://b:2/")
    s3 = Settings(tmp_path / "s.json")
    assert [c["url"] for c in s3["channels"]] == ["http://a:1", "http://b:2"]
    assert [c["name"] for c in s3["channels"]] == ["實驗室內網", "VPN"]
