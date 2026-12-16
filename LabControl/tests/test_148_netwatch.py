"""1.0.62：流量異常紀錄（誰在用）、長間隔的差值攤平、計數錯亂不算、GitHub 下載上限、NAS 不會被停網。"""
from __future__ import annotations

from labhub import netusage as nu
from labhub import netwatch
from tests.test_143_netsites import XML2, Clock, FakeNG


class Meter:
    """路由器：Today 計數（MB）可以改。"""
    port, ssl = 5000, False

    def __init__(self):
        self.up, self.down = 10.0, 100.0

    def traffic_meter(self):
        return {"TodayUpload": self.up, "TodayDownload": self.down}

    def info(self):
        return {}

    def attached_devices(self):
        return nu.parse_attached2(XML2)

    def block_enabled(self):
        return True

    def set_block(self, mac, on):
        pass


def test_alert_records_who_was_using_the_network(tmp_path):
    clk = Clock()
    st = nu.NetUsage(tmp_path, now=clk)
    st.cfg["router"].update(host="192.0.2.1", enabled=True)
    sent = []
    st._notify_owner = lambda *a, **k: sent.append(a)
    r = Meter()
    st.poll_router(r)
    # 一台電腦在下載（桌面版回報速率），路由器 2 分鐘多了 6 GB（≈ 400 Mbps）
    st.report_device({"id": "nm-0123456789abcdef", "host": "LAB-PC7", "ip": "192.168.50.77", "user": "u",
                      "rate": {"up": 1e5, "down": 3e7}, "days": {}})
    clk.t += 120
    r.down += 6 * 1024
    st.poll_router(r)
    v = netwatch.view(st)
    assert len(v["events"]) == 1 and v["events"][0]["ongoing"] and v["events"][0]["down"] == 6 * 1024 ** 3
    snap = v["events"][0]["snaps"][0]
    assert snap["router"]["down"] > 25e6 and any(x["name"] == "LAB-PC7" and x["kind"] == "pc" for x in snap["rates"])
    assert sent and sent[0][0] == "netalert" and "LAB-PC7" in sent[0][3]
    # 降回去 → 這一筆結束，總量與持續時間
    clk.t += 120
    r.down += 10
    st.poll_router(r)
    e = netwatch.view(st)["events"][0]
    assert not e["ongoing"] and e["duration"] >= 120 and len(sent) == 1


def test_long_gap_is_spread_and_impossible_jumps_are_dropped(tmp_path):
    clk = Clock()
    st = nu.NetUsage(tmp_path, now=clk)
    st.cfg["router"].update(host="192.0.2.1", enabled=True)
    st._notify_owner = lambda *a, **k: None
    r = Meter()
    st.poll_router(r)
    clk.t += 3600                                  # Hub 一小時沒讀到路由器
    r.down += 3600                                 # 3.6 GB
    st.poll_router(r)
    cells = st.recent.data["router"]
    assert len(cells) >= 59 and max(c[1] for c in cells.values()) < 100 * 1024 ** 2     # 攤到每一分鐘，不是一根尖峰
    clk.t += 120
    r.down += 500 * 1024                           # 2 分鐘 500 GB（> 5 Gbps）= 計數錯亂
    day = dict(st.router["days"][st.today()])
    st.poll_router(r)
    assert st.router["days"][st.today()] == day and st.status["router_glitch"]["down"] > 0


def test_github_download_budget(tmp_path):
    import threading

    from labhub import github_sync as gs

    class C:
        dir = tmp_path / "staging"
    C.dir.mkdir()
    g = gs.GithubSync.__new__(gs.GithubSync)
    g.console, g.lock, g.job, g.cfg_path = C, threading.Lock(), None, tmp_path / "github.json"
    f = {"name": "LabLogViewer_v9.9.9_macos-universal.dmg", "size": 300 * 1024 ** 2}
    assert g._budget(f) == "" and g._budget(f) == ""
    assert "24 小時內已經下載 2 次" in g._budget(f)                          # 同一個檔一天最多 2 次
    big = {"name": "Huge_v1.0.0_windows.exe", "size": 9 * 1024 ** 3}
    assert "每日上限" in g._budget(big)


def test_nas_and_router_are_never_blocked(tmp_path):
    from labhub import netreg as nr

    clk = Clock()
    st = nu.NetUsage(tmp_path, now=clk)
    st.cfg["router"].update(host="192.168.50.1", enabled=True)
    st.cfg["nas"]["host"] = "192.168.50.2"
    nr.set_enforce(st, "main", True, 15, monitor=True)
    nas = {"mac": "00:11:32:aa:bb:cc", "ip": "192.168.50.2", "name": "DESKTOP-NAS", "first": clk.t - 99999}
    router = {"mac": "00:11:32:aa:bb:cd", "ip": "192.168.50.1", "name": "RAX200", "first": clk.t - 99999}
    pc = {"mac": "10:00:00:00:00:40", "ip": "192.168.50.40", "name": "DESKTOP-X1", "first": clk.t - 99999}
    clk.t += 86400
    assert nr.state_of(st, "main", nas)["how"] == "protected"
    assert nr.state_of(st, "main", router)["how"] == "protected"
    assert nr.want_blocked(st, "main", [nas, router, pc]) == {"10:00:00:00:00:40": "unmonitored"}
    nr.register_protected_mac(st, "00:11:32:aa:bb:cc")                          # 記住 NAS 的 MAC：IP 變了也不擋
    assert nr.state_of(st, "main", dict(nas, ip="192.168.50.99"))["how"] == "protected"
    ng = FakeNG(enabled=True)
    import pytest
    with pytest.raises(Exception):
        nr.check_block_allowed(st, "00:11:32:aa:bb:cc", "192.168.50.99")       # 手動封鎖也擋下來
    assert ng.calls == []
