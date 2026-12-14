"""對真的 Hub（同一個 repo 的 labhub）與測試用論文庫：連線偵測、登入、論文庫登入、量測摘要、更新查詢。"""
from __future__ import annotations

import json
import time
import urllib.request

import pytest

from qelapp import update as upd
from qelapp.channels import ChannelManager
from qelapp.hub import HubClient, HubError, paperlib_login, ping, request
from qelapp.ui.login import do_login
from qelapp.watch import MeasureWatcher


def test_ping(hub):
    r = ping(hub["base"])
    assert r["server"] == "labhub" and r["ms"] >= 0
    with pytest.raises(HubError):
        ping(hub["paperlib"])                            # 不是 Hub
    with pytest.raises(HubError):
        ping("http://127.0.0.1:9", 1.0)                 # 沒有人在聽


def test_channels_on_real_hub(hub):
    cm = ChannelManager([{"key": "lan", "name": "330 內網", "url": "http://127.0.0.1:9"},
                         {"key": "vpn", "name": "VPN", "url": hub["base"]}])
    assert cm.start().new == "vpn" and cm.status["vpn"].hub


def test_login_me_logout(hub):
    cl = HubClient(hub["base"])
    with pytest.raises(HubError) as e:
        cl.login("alice", "wrong")
    assert e.value.code == 401
    with pytest.raises(HubError) as e:
        cl.login("carol", "carolpw")
    assert str(e.value) == "need_2fa"
    r = cl.login("carol", "carolpw", "123456")
    assert r["token"].startswith("u_")
    me = cl.me()
    assert me["user"]["username"] == "carol" and me["paperlib_url"] == hub["paperlib"]
    # 從另一個主機名（第二條通道）連，論文庫網址也跟著是那個主機
    me2 = HubClient(hub["base2"], cl.token).me()
    assert me2["paperlib_url"] == hub["paperlib2"]
    cl.logout()
    with pytest.raises(HubError) as e:
        cl.me()
    assert e.value.code == 401


def test_do_login_also_logs_into_paperlib(hub):
    r = do_login(hub["base"], "admin", "adminpw")
    assert r["user"]["owner"] and r["paperlib_url"] == hub["paperlib"] and not r["paperlib_error"]
    sess = r["paperlib"][hub["paperlib"]]
    st, me, _ = request(hub["paperlib"], "GET", "/api/me", headers={"Cookie": f"plsession={sess}", "X-PL": "1"})
    assert st == 200 and me["username"] == "admin"
    with pytest.raises(HubError):
        paperlib_login(hub["paperlib"], "admin", "nope")


def _post_m(hub, body):
    req = urllib.request.Request(hub["base"] + "/api/m/LAB-9/update", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {hub['token']}"})
    urllib.request.urlopen(req, timeout=5).read()


def test_measurement_end_from_hub(hub):
    cl = HubClient(hub["base"])
    cl.login("admin", "adminpw")
    w = MeasureWatcher()
    t0 = time.time()
    _post_m(hub, {"host": "LAB-9", "run": {"id": "r9", "name": "單張", "state": "running", "started": t0}})
    assert w.feed(cl.measurements()) == []
    _post_m(hub, {"host": "LAB-9", "run": {"id": "r9", "name": "單張", "state": "finished", "started": t0,
                                           "finished": t0 + 30, "elapsed": 30}})
    ev = w.feed(cl.measurements())
    assert [e["station"] for e in ev] == ["LAB-9"] and ev[0]["title"] == "✅ 量測完成"


def test_update_check_on_hub_without_registration(hub):
    cl = HubClient(hub["base"])
    assert upd.check(cl, "0.1.0", "windows") is None      # Hub 還沒登記 qelapp：不出錯、沒有更新
