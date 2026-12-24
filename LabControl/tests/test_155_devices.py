"""1.0.82：每台電腦自己的憑證、控制代理密鑰、回報核准、電腦瀏覽器改用桌面版。"""
import json
import threading
import urllib.error
import urllib.request

import pytest

from labhub import devices as dv
from labhub import webui
from labhub.console import AgentLink, ConsoleError
from labhub.server import Config, make_server
from tests import fake_paperlib as fp

SHARED = "shared-token-1"
WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
APP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) QtWebEngine/6.8.1 Chrome/122.0.6261.171 Safari/537.36"
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OP = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def call(url, method="GET", body=None, **headers):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={k.replace("_", "-"): v for k, v in headers.items()})
    try:
        with OP.open(req, timeout=10) as r:
            code, raw, hd = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        code, raw, hd = e.code, e.read(), e.headers
    try:
        return code, json.loads(raw), hd
    except ValueError:
        return code, raw.decode("utf-8", "replace"), hd


def bearer(t):
    return {"Authorization": "Bearer " + t}


@pytest.fixture
def hub(tmp_path):
    psrv, _, purl = fp.start()
    srv, state = make_server(Config(tmp_path / "hub", token=SHARED, paperlib_url=purl), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    tok = {u: call(url + "/api/platform/login", "POST", {"username": u, "password": p})[1]["token"]
           for u, p in (("admin", "adminpw"), ("alice", "alicepw"))}
    yield url, state, tok
    srv.shutdown()
    psrv.shutdown()


C = "/api/platform/console"


def test_hub_maintenance_is_owner_only(hub):
    url, state, tok = hub
    for path in ("/api/hub/update", "/api/hub/install", "/api/hub/restart"):
        assert call(url + path, "POST", {}, **bearer(SHARED))[0] == 403
        assert call(url + path, "POST", {}, **bearer(tok["alice"]))[0] == 403


def test_each_measure_pc_has_its_own_token(hub):
    url, state, tok = hub
    boss = bearer(tok["admin"])
    assert call(url + C + "/devices", **bearer(tok["alice"]))[0] == 403
    assert call(url + C + "/devices", **bearer(SHARED))[0] == 403
    a = call(url + C + "/devices", "POST", {"name": "LAB-A"}, **boss)[1]
    b = call(url + C + "/devices", "POST", {"name": "LAB-B"}, **boss)[1]
    assert a["token"].startswith("d_") and a["token"] != b["token"]
    assert call(url + C + "/devices", "POST", {"name": "壞 名稱"}, **boss)[0] == 400
    ta, tb = bearer(a["token"]), bearer(b["token"])
    for t in (ta, tb):
        assert call(url + "/api/nodes/LAB-A/status", "POST", {"state": "idle"}, **t)[0] == 200
        assert call(url + "/api/platform/projects", **t)[0] in (200, 503)
        assert call(url + "/api/notebook", **t)[0] == 403                     # 只能用在量測
        assert call(url + C + "/devices", **t)[0] == 403
        assert call(url + "/api/hub/restart", "POST", {}, **t)[0] == 403
    # 存檔裡沒有 token 本身，控制台也看不到
    raw = state.creds.path.read_text(encoding="utf-8")
    assert a["token"] not in raw and "hash" not in json.dumps(call(url + C + "/devices", **boss)[1])
    # 停用 A 不影響 B
    assert call(url + C + f"/devices/{a['id']}", "PATCH", {"disabled": True}, **boss)[0] == 200
    code, r, _ = call(url + "/api/state", **ta)
    assert code == 401 and "停用" in r["error"]
    assert call(url + "/api/state", **tb)[0] == 200
    # 換新：舊的立刻失效，編號不變
    b2 = call(url + C + "/devices", "POST", {"name": "lab-b"}, **boss)[1]
    assert b2["id"] == b["id"] and call(url + "/api/state", **tb)[0] == 401
    assert call(url + "/api/state", **bearer(b2["token"]))[0] == 200
    # 重新啟動後還在
    state.creds.save(force=True)
    again = dv.DeviceStore(state.cfg.data_dir)
    assert again.check_token(b2["token"])[0]["name"] == "lab-b" and again.check_token(a["token"])[0] is None
    # 個人與單機 token 不能放在網址；共用的（過渡期）還可以
    assert call(url + "/api/state?token=" + b2["token"])[0] == 401
    assert call(url + "/api/state?token=" + SHARED)[0] == 200


def test_shared_token_can_be_retired(hub):
    url, state, tok = hub
    boss = bearer(tok["admin"])
    assert call(url + "/api/nodes/LAB-A/status", "POST", {"state": "idle"}, **bearer(SHARED))[0] == 200
    v = call(url + C + "/devices", **boss)[1]
    assert v["shared"]["enabled"] and v["shared"]["seen"][0]["node"] == "LAB-A"
    code, r, _ = call(url + C + "/devices/shared", "PUT", {"enabled": False}, **boss)
    assert code == 400 and "7 天" in r["error"]                               # 還有人在用：要確認
    assert call(url + C + "/devices/shared", "PUT", {"enabled": False, "force": True}, **boss)[0] == 200
    code, r, _ = call(url + "/api/state", **bearer(SHARED))
    assert code == 401 and "共用 token 已停用" in r["error"]
    assert call(url + "/?token=" + SHARED)[2]["Location"].startswith("/login")
    assert "共用 token 已停用" in call(url + "/api/ping", **bearer(SHARED))[1]["why"]
    assert call(url + C + "/devices/shared", "PUT", {"enabled": True}, **boss)[0] == 200
    assert call(url + "/api/state", **bearer(SHARED))[0] == 200


def test_error_says_what_is_wrong(hub):
    url, _, _ = hub
    assert "沒有登入" in call(url + "/api/state")[1]["error"]
    assert "不一樣" in call(url + "/api/state", **bearer("wrong"))[1]["error"]
    assert "登入已失效" in call(url + "/api/state", **bearer("u_gone"))[1]["error"]
    assert "換新或刪除" in call(url + "/api/state", **bearer("d_gone"))[1]["error"]


def _site(state, did):
    from labhub import netsites, netusage

    class H:
        pass
    st = netusage.store(state)
    netsites.set_sites(st, {"sites": [{"id": "other", "name": "另一間", "subnets": ["10.20.0.0/24"], "collector": did,
                                       "router": {"host": "10.20.0.1", "user": "admin", "password": "r0uter"}}]})
    return st


def test_router_settings_only_for_approved_collector(hub):
    url, state, tok = hub
    boss = bearer(tok["admin"])
    _site(state, "nm-col00001")
    rep = {"id": "nm-col00001", "host": "COL-PC", "on_net": True, "days": {}, "gw": {"ip": "10.20.0.1", "mac": "aa:bb:cc:00:00:01"}}
    U = url + "/api/netusage/report"
    code, r, _ = call(U, "POST", rep)
    assert code == 200 and "collect" not in r and "r0uter" not in json.dumps(r) and r["credential"] == "none"
    assert call(url + C + "/devices", **boss)[1]["collectors"][0]["state"] == "old"
    key = dv.new_report_key()
    r = call(U, "POST", rep, X_QEL_Device_Key=key)[1]
    assert "collect" not in r and r["credential"] == "pending"
    # 一般成員登入：核准回報，但不能代讀路由器
    assert call(url + "/api/platform/device-key", "POST", {"key": key, "host": "COL-PC"}, **bearer(tok["alice"]))[1]["state"] == "ok"
    assert "collect" not in call(U, "POST", rep, X_QEL_Device_Key=key)[1]
    c = call(url + C + "/devices", **boss)[1]["collectors"][0]
    assert c["state"] == "pending"
    assert call(url + C + f"/reporters/{c['reporter']}", "PUT", {"collector": True}, **boss)[0] == 200
    assert call(U, "POST", rep, X_QEL_Device_Key=key)[1]["collect"]["password"] == "r0uter"
    # 別台冒用同一個代號（沒有憑證、或用自己的憑證）拿不到
    for hd in ({}, {"X_QEL_Device_Key": dv.new_report_key()}):
        r = call(U, "POST", rep, **hd)[1]
        assert "collect" not in r and "site_dhcp" not in r
    cols = call(url + C + "/devices", **boss)[1]["collectors"]
    assert len(cols) == 1 and cols[0]["state"] == "ok" and cols[0]["reporter"] == c["reporter"]     # 冒用的不會列出來


def test_strict_reports(hub):
    url, state, tok = hub
    boss = bearer(tok["admin"])
    rep = {"host": "PC1", "user": "u", "version": "1", "aedt": {"running": False}}
    assert call(url + "/api/hfss/usage", "POST", rep)[0] == 200                # 舊版程式：過渡期照收
    assert call(url + C + "/reporters/strict", "PUT", {"enabled": True}, **boss)[0] == 400
    assert call(url + C + "/reporters/strict", "PUT", {"enabled": True, "force": True}, **boss)[0] == 200
    for path in ("usage", "lmstat", "event", "lmlog"):
        assert call(url + "/api/hfss/" + path, "POST", rep)[0] == 403
    key = dv.new_report_key()
    assert call(url + "/api/hfss/usage", "POST", rep, X_QEL_Device_Key=key)[0] == 403
    assert call(url + C + "/reporters/approve", "POST", {}, **boss)[1]["approved"] == 1
    assert call(url + "/api/hfss/usage", "POST", rep, X_QEL_Device_Key=key)[0] == 200
    r = call(url + C + "/devices", **boss)[1]
    assert r["plain"] == []                                                   # 更新好的那台不再算舊版
    rid = r["reporters"][0]["id"]
    call(url + C + f"/reporters/{rid}", "PUT", {"state": "blocked"}, **boss)
    call(url + C + "/reporters/strict", "PUT", {"enabled": False}, **boss)
    assert call(url + "/api/hfss/usage", "POST", rep, X_QEL_Device_Key=key)[0] == 403
    assert call(url + "/api/platform/device-key", "POST", {"key": key}, **bearer(tok["alice"]))[0] == 400


def test_store_limits_and_broken_file(tmp_path):
    t = [1000.0]
    st = dv.DeviceStore(tmp_path, now=lambda: t[0])
    for i in range(dv.MAX_REPORTERS + 20):
        t[0] += 1
        st.report(dv.new_report_key(), "net", "1.1.1.1", host=f"H{i}")
        st.report("", "net", f"2.2.{i // 250}.{i % 250}")
        st.shared_ok(f"3.3.{i // 250}.{i % 250}")
    assert len(st.reporters) <= dv.MAX_REPORTERS and len(st.plain) <= dv.MAX_SEEN and len(st.shared["seen"]) <= dv.MAX_SEEN
    st.save(force=True)
    t[0] += dv.KEEP_S + 1000
    st.report("", "net", "9.9.9.9")
    st.save(force=True)
    assert st.reporters == {} and len(st.plain) == 1
    st.path.write_text("{broken", encoding="utf-8")
    assert dv.DeviceStore(tmp_path).tokens == {} and st.path.with_suffix(".bad").exists()


# ---- 控制代理 ----------------------------------------------------------------------------
@pytest.fixture
def agent(tmp_path):
    from labhub.agent import AgentConfig, make_agent_server

    (tmp_path / "data").mkdir()
    (tmp_path / "labhub").mkdir()
    cfg = AgentConfig(tmp_path, "hub", "http://127.0.0.1:9", "http://127.0.0.1:9", SHARED)
    srv, ag = make_agent_server(cfg, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", ag, tmp_path
    srv.shutdown()


def test_agent_switches_to_its_own_key(agent):
    url, ag, root = agent
    assert call(url + "/api/agent", **bearer(SHARED))[0] == 200                # 更新途中：舊 Hub 還連得上
    link = AgentLink(url, SHARED, root / "data")
    assert link.status()["agent_version"] and link.mode == "key"
    code, r, _ = call(url + "/api/agent", **bearer(SHARED))                    # Hub 用密鑰連上之後就不收共用 token
    assert code == 401 and "agent_key" in r["error"]
    assert call(url + "/api/agent/jobs?action=restart", "POST", {}, **bearer(SHARED))[0] == 401
    key = (root / "data" / "agent_key").read_text(encoding="utf-8").strip()
    assert len(key) == 64 and call(url + "/api/agent", **bearer(key))[0] == 200     # 救援：拿檔案裡的密鑰登入
    assert call(url + "/api/agent")[0] == 401
    # 手動換回 1.0.81 以前的版本：共用 token 要能用
    from labhub.agent import Job

    old = root / "old"
    old.mkdir()
    (old / "__init__.py").write_text('__version__ = "1.0.81"\n', encoding="utf-8")
    ag._replace_from(Job("rollback", [("replace", "換")], "t"), old)
    assert call(url + "/api/agent", **bearer(SHARED))[0] == 200


def test_agent_limits_wrong_tries(agent):
    url, ag, root = agent
    for _ in range(ag.guard.n):
        assert call(url + "/api/agent", **bearer("nope"))[0] == 401
    code, r, _ = call(url + "/api/agent", **bearer(SHARED))
    assert code == 401 and "分鐘後" in r["error"]
    assert AgentLink(url, SHARED, root / "data").status()["agent_version"]      # Hub 用密鑰不受影響


def test_new_hub_with_old_agent(tmp_path, monkeypatch):
    """控制代理還是 1.0.81（只認共用 token）：先用共用 token；它更新後自動改用密鑰。"""
    (tmp_path / "data").mkdir()
    link = AgentLink("http://agent", SHARED, tmp_path / "data")
    link.RETRY_S = 0
    new = [False]

    def send(method, path, data, timeout, headers):
        t = headers["Authorization"][7:]
        ok = t == dv.agent_key(tmp_path / "data") if new[0] else t == SHARED
        if path == "/api/ping":
            return {"ok": True, "auth": ok}
        if not ok:
            raise ConsoleError(502, "控制代理回應 401：x")
        return {"by": t}
    monkeypatch.setattr(link, "_send", send)
    assert link.status()["by"] == SHARED and link.mode == "shared"
    new[0] = True
    assert link.status()["by"] == dv.agent_key(tmp_path / "data") and link.mode == "key"


# ---- 電腦瀏覽器 --------------------------------------------------------------------------
def test_desktop_browser_is_sent_to_the_app(hub):
    url, state, tok = hub
    ck = lambda t, more="": f"labhub_token={t}" + more                         # noqa: E731
    assert call(url + "/", User_Agent=WIN)[2]["Location"] == "/get"
    assert call(url + "/get", User_Agent=WIN)[0] == 200                        # 下載頁不用登入
    a = ck(tok["alice"])
    for path in ("/portal", "/live", "/network", "/printer", "/notebook", "/setup"):
        code, page, _ = call(url + path, User_Agent=WIN, Cookie=a)
        assert code == 200 and "請改用量子工程平台桌面版" in page and "/web/open?next=" + path in page, path
        for ua in (APP, PHONE, "QELApp-Android/0.3.11", "Python-urllib/3.12"):
            assert "請改用量子工程平台桌面版" not in call(url + path, User_Agent=ua, Cookie=a)[1], (path, ua)
        assert "請改用量子工程平台桌面版" not in call(url + path, User_Agent=WIN, Cookie=ck(tok["admin"]))[1]
    # 暫時開啟
    code, _, hd = call(url + "/web/open?next=/live", User_Agent=WIN, Cookie=a)
    assert code == 303 and hd["Location"] == "/live" and "qel_web=1" in hd["Set-Cookie"]
    assert call(url + "/web/open?next=//evil.example", User_Agent=WIN)[2]["Location"] == "/portal"
    assert "桌面版" not in call(url + "/setup", User_Agent=WIN, Cookie=a + "; qel_web=1")[1][:400]
    # API、登入、設備登記不受影響
    assert call(url + "/api/platform/me", User_Agent=WIN, Cookie=a)[0] == 200
    assert "請改用" not in call(url + "/login", User_Agent=WIN)[1] and "請改用" not in call(url + "/reg", User_Agent=WIN)[1]
    # 站長切換模式
    boss = bearer(tok["admin"])
    assert call(url + C + "/webui", "PUT", {"mode": "x"}, **boss)[0] == 400
    assert call(url + C + "/webui", "PUT", {"mode": "off"}, **boss)[0] == 200
    page = call(url + "/live", User_Agent=WIN, Cookie=a + "; qel_web=1")[1]
    assert "請改用量子工程平台桌面版" in page and "hidden>這次先用網頁" in page
    assert call(url + C + "/webui", "PUT", {"mode": "on"}, **boss)[0] == 200
    assert "請改用" not in call(url + "/live", User_Agent=WIN, Cookie=a)[1]
    del state._webui
    assert webui.mode(state) == "on"


def test_login_page_locks_after_wrong_shared_token(hub):
    url, state, _ = hub

    def form(t):
        req = urllib.request.Request(url + "/login", data=f"token={t}".encode(), method="POST")
        try:
            with OP.open(req, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    for _ in range(state.creds.guard.n):
        assert form("bad")[0] == 401
    code, page = form(SHARED)
    assert code == 401 and "分鐘後再試" in page
