"""1.0.70：實驗室網站的狀態分頁——qel-web 的訪問統計、Hub 的檢查、通知、到期日、Cloudflare、控制代理自動再啟動。"""
from __future__ import annotations

import datetime as dt
import json
import urllib.request

import pytest

from labhub import webgate
from labhub import website as ws
from labhub.server import HubHTTPError
from tests.test_150_webgate import _open, env  # noqa: F401  （共用 qel-web 的測試環境）
from tests.test_151_printer import _call, hub  # noqa: F401


def _get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


def test_gate_counts_visits_and_gives_stats_only_to_the_hub(env):  # noqa: F811
    g = env["gate"]
    for p in ("/", "/", "/people/x"):
        assert _open(g + p)[0] == 200
    _open(g + "/api/v1/health")                                    # Hub 的健康檢查不算
    sec = webgate.gate_secret(env["tmp"] / "hub")
    assert _get(g + "/api/web/_stats")[0] == 404
    assert _get(g + "/api/web/_stats", {"X-QEL-Gate-Stats": "wrong" * 10})[0] == 404
    assert _get(g + "/api/web/_stats", {"X-QEL-Gate-Stats": sec, "CF-Ray": "abc"})[0] == 404   # 經 Cloudflare 來的不給
    st, d = _get(g + "/api/web/_stats", {"X-QEL-Gate-Stats": sec})
    assert st == 200 and d["boot"]
    today = d["days"][webgate.time.strftime("%Y-%m-%d")]
    assert today["pages"] == 3 and today["visitors"] == 1 and today["bytes"] > 0
    assert "ip" not in json.dumps(d).lower().replace("ext_requests", "")    # 不回傳 IP
    # Hub 拿來存起來
    store = ws.WebsiteStore(env["tmp"] / "hub", web_url=g, gate_secret=lambda: sec)
    assert store._pull_stats() is None
    assert store.stats_days(3)[-1]["pages"] == 3
    # 健康檢查帶網站版本
    assert store._health(g, True)["site"] == "0.1.0"


def test_stats_from_two_runs_of_qel_web_add_up(tmp_path):
    now = [1_800_000_000.0]
    day = ws._day(now[0])
    replies = [{"boot": "a", "days": {day: {"pages": 5, "visitors": 2, "bytes": 100}}},
               {"boot": "a", "days": {day: {"pages": 7, "visitors": 3, "bytes": 150}}},     # 同一次啟動：取最新
               {"boot": "b", "days": {day: {"pages": 1, "visitors": 1, "bytes": 10}}}]       # 重新啟動：加上去

    def fetch(method, url, headers, body, timeout, direct):
        return 200, {}, json.dumps(replies.pop(0)).encode()
    st = ws.WebsiteStore(tmp_path, now=lambda: now[0], fetch=fetch, web_url="http://w", gate_secret=lambda: "s" * 40)
    for _ in range(3):
        assert st._pull_stats() is None
    t = st.stats_days(1)[0]
    assert (t["pages"], t["visitors"], t["bytes"]) == (8, 4, 160)
    # 存檔後重新開也在
    st._write("state.json", st.state)
    assert ws.WebsiteStore(tmp_path, now=lambda: now[0]).stats_days(1)[0]["pages"] == 8


class FakeNet:
    def __init__(self):
        self.internal_ok = True
        self.external = "ok"
        self.calls = []

    def __call__(self, method, url, headers, body, timeout, direct):
        self.calls.append(url)
        if url.startswith("http://w/api/v1/health"):
            if not self.internal_ok:
                raise OSError("refused")
            return 200, {}, b'{"status":"ok","site":"0.1.0"}'
        if url.startswith("http://w/api/web/_stats"):
            return 200, {}, b'{"boot":"x","days":{}}'
        if url.startswith("https://www.example.org/api/v1/health"):
            if self.external == "ok":
                return 200, {}, b'{"status":"ok"}'
            if self.external == "challenge":
                return 403, {"cf-mitigated": "challenge"}, b"<html>challenge</html>"
            return 530, {}, b"error 1033"
        if url.endswith("/zones?name=example.org"):
            assert headers["Authorization"] == "Bearer " + "t" * 40
            return 200, {}, json.dumps({"success": True, "result": [{
                "id": "zone1", "name": "example.org", "status": "active", "plan": {"name": "Free Website"},
                "name_servers": ["a.ns.cloudflare.com", "b.ns.cloudflare.com"], "account": {"id": "acc1"}}]}).encode()
        if url.endswith("/graphql"):
            q = json.loads(body)
            assert q["variables"]["z"] == "zone1"
            return 200, {}, json.dumps({"data": {"viewer": {"zones": [{"httpRequests1dGroups": [
                {"dimensions": {"date": "2027-01-14"}, "sum": {"requests": 900, "bytes": 5_000_000,
                                                               "cachedBytes": 4_000_000, "pageViews": 120, "threats": 2},
                 "uniq": {"uniques": 40}}]}]}}}).encode()
        if url.endswith("/accounts/acc1/cfd_tunnel?is_deleted=false"):
            return 200, {}, json.dumps({"success": True, "result": [{"name": "qel-web", "status": "healthy"}]}).encode()
        raise AssertionError(url)


def _store(tmp_path, net, now, sent):
    return ws.WebsiteStore(tmp_path, now=lambda: now[0], fetch=net, web_url="http://w", gate_secret=lambda: "s" * 40,
                           notify=lambda t, b: sent.append((t, b)),
                           agent_status=lambda: {"web": {"name": "qel-web", "running": True},
                                                 "tunnel": {"name": "qel-tunnel", "running": False, "status": "exited"}})


def test_checks_uptime_down_alert_and_recovery(tmp_path):
    now, sent, net = [1_800_000_000.0], [], FakeNet()
    st = _store(tmp_path, net, now, sent)
    assert st.view(True)["summary"]["state"] == "unknown"
    assert st.check(force=True)
    v = st.view(True)
    assert v["summary"]["state"] == "warn" and "對外網址" in v["summary"]["text"]      # 還沒設定對外網址
    st.configure({"public_url": "https://www.example.org/", "domain": "", "registrar": "DigitalPlat"})
    assert st.zone() == "example.org" and st.cfg["public_url"] == "https://www.example.org"
    st.check(force=True)
    v = st.view(True)
    assert v["summary"]["state"] == "up" and v["external"]["ok"] and v["uptime"]["24h"] == 100.0
    assert v["containers"]["tunnel"]["running"] is False
    # 太頻繁：略過
    assert not st.check(force=False)
    # 外面不通：第 3 次才通知
    net.external = "down"
    for i in range(4):
        now[0] += 300
        st.check(force=True)
        if i < 2:
            assert not sent
    assert len(sent) == 1 and "連不到" in sent[0][0] and "qel-tunnel" in sent[0][1]
    v = st.view(True)
    assert v["summary"]["state"] == "down" and v["uptime"]["24h"] < 100
    # Cloudflare 擋下檢查 → 算網站好的（注意），並通知恢復
    net.external = "challenge"
    now[0] += 300
    st.check(force=True)
    assert st.view(True)["summary"]["state"] == "warn" and "恢復" in sent[-1][0]
    # 內網也不通 → qel-web 有問題
    net.internal_ok = False
    now[0] += 300
    st.check(force=True)
    assert "qel-web" in st.view(True)["summary"]["text"]


def test_expiry_reminders_and_owner_only_account(tmp_path):
    now, sent, net = [1_800_000_000.0], [], FakeNet()
    st = _store(tmp_path, net, now, sent)
    today = dt.date.fromtimestamp(now[0])
    st.configure({"expires": (today + dt.timedelta(days=300)).isoformat(), "renew_days": 180,
                  "account_email": "lab@example.org", "admin_name": "管理員甲", "admin_phone": "0900-000-000",
                  "notes": "備註"})
    st.check(force=True)
    e = st.view(True)["expiry"]
    assert e["state"] == "ok" and e["days_left"] == 300 and not sent
    st.configure({"expires": (today + dt.timedelta(days=100)).isoformat()})
    now[0] += 120
    st.check(force=True)
    assert st.view(True)["expiry"]["state"] == "renew" and "續約" in sent[-1][0]
    n = len(sent)
    now[0] += 120
    st.check(force=True)
    assert len(sent) == n                                            # 同一個提醒只送一次
    st.configure({"expires": (today + dt.timedelta(days=5)).isoformat()})
    now[0] += 120
    st.check(force=True)
    assert st.view(True)["expiry"]["state"] == "soon" and "快到期" in sent[-1][0]
    st.configure({"expires": (today - dt.timedelta(days=1)).isoformat()})
    now[0] += 120
    st.check(force=True)
    assert st.view(True)["expiry"]["state"] == "expired" and "過期" in sent[-1][0]
    # 帳號資訊只有站長看得到
    member = st.view(False)
    assert "account" not in member and "config" not in member
    assert "lab@example.org" not in json.dumps(member, ensure_ascii=False)
    owner = st.view(True)
    assert owner["account"]["admin_name"] == "管理員甲" and owner["account"]["account_email"] == "lab@example.org"
    # 設定檢查
    for bad in ({"public_url": "ftp://x"}, {"public_url": "https://x.org/path"}, {"account_email": "nope"},
                {"expires": "2027-02-30"}, {"expires": "明天"}, {"domain": "bad domain"}, {"cf_token": "短"}):
        with pytest.raises(HubHTTPError):
            st.configure(bad)


def test_cloudflare_analytics_and_tunnel(tmp_path):
    now, sent, net = [1_800_000_000.0], [], FakeNet()
    st = _store(tmp_path, net, now, sent)
    st.configure({"public_url": "https://www.example.org", "cf_token": "t" * 40})
    assert st.config_view()["has_cf_token"] and "cf_token" not in st.config_view()
    st.check(force=True)
    cf = st.view(True)["cf"]
    assert cf["configured"] and cf["zone"]["status"] == "active" and "id" not in cf["zone"] and "account" not in cf["zone"]
    assert cf["days"][0]["bytes"] == 5_000_000 and cf["days"][0]["uniques"] == 40
    assert cf["tunnels"] == [{"name": "qel-web", "status": "healthy", "conns_active_at": ""}] and not cf["errors"]
    # token 不會出現在畫面或狀態檔
    assert "t" * 40 not in json.dumps(st.view(True)) and "t" * 40 not in (tmp_path / "website" / "state.json").read_text()
    # 30 分鐘內不重拿
    k = len([c for c in net.calls if c.endswith("/graphql")])
    now[0] += 300
    st.check(force=True)
    assert len([c for c in net.calls if c.endswith("/graphql")]) == k
    st.configure({"cf_token_clear": True})
    assert not st.view(True)["cf"]["configured"]


def test_pages_and_permissions(hub, monkeypatch):  # noqa: F811
    monkeypatch.setenv("LABHUB_WEB_URL", "http://127.0.0.1:9")
    u, admin, alice = hub["url"], hub["admin"], hub["alice"]
    assert _call(u + "/website", cookie=alice)[0] == 200
    code, v = _call(u + "/api/website", cookie=alice)
    assert code == 200 and "account" not in v
    assert _call(u + "/api/website/config", "PUT", {"admin_name": "x"}, alice)[0] == 403
    code, r = _call(u + "/api/website/config", "PUT", {"admin_name": "管理員甲", "account_email": "lab@example.org",
                                                         "public_url": "https://www.example.invalid"}, admin)
    assert code == 200 and r["config"]["admin_name"] == "管理員甲"
    code, v = _call(u + "/api/website", cookie=admin)
    assert v["account"]["account_email"] == "lab@example.org"
    code, v = _call(u + "/api/website/check", "POST", {}, alice)
    assert code == 200 and v["summary"]["state"] == "down"           # 測試裡沒有 qel-web
    assert "lab@example.org" not in json.dumps(v)


# ---------------------------------------------------------------------------------------------- 控制代理
class FakeDocker:
    def __init__(self):
        self.state = {"Status": "created", "Running": False,
                      "Error": "failed to create task for container: failed to initialize logging driver: database is locked"}
        self.started = []
        self.log_reads = 0

    def inspect(self, name):
        if name != "qel-indexer":
            return None
        return {"Id": "abc", "State": dict(self.state), "RestartCount": 0}

    def start(self, cid):
        self.started.append(cid)

    def logs(self, cid, tail):
        self.log_reads += 1
        return ["line"]


def test_agent_restarts_containers_stuck_on_the_log_database(tmp_path):
    from labhub.agent import Agent, AgentConfig

    a = Agent(AgentConfig(tmp_path, "labcontrol-hub", "http://x", "unix:///nonexistent", None))
    d = a.docker = FakeDocker()
    assert a.heal_once(1000.0) == ["qel-indexer"] and d.started == ["abc"]
    assert a.heal_once(1030.0) == []                                 # 90 秒內不重試
    assert a.heal_once(1100.0) == ["qel-indexer"]
    st = a.indexer_status()
    assert st["heal"]["last"] == "started" and len(st["heal"]["tries"]) == 2
    assert d.log_reads == 0                                          # 建立中不讀紀錄（不跟 Docker 搶）
    # 被人停掉的（沒有錯誤）→ 不動
    d.state = {"Status": "exited", "Running": False, "Error": ""}
    assert a.heal_once(2000.0) == []
    # 在跑：紀錄 2 分鐘內只讀一次
    d.state = {"Status": "running", "Running": True, "Error": "", "StartedAt": "t1"}
    a.indexer_status()
    a.indexer_status()
    assert d.log_reads == 1
    d.state["StartedAt"] = "t2"                                     # 重新啟動過 → 重讀
    a.indexer_status()
    assert d.log_reads == 2
    b = a.container_brief("qel-indexer")
    assert b["running"] and "log" not in b
    assert a.container_brief("qel-tunnel")["status"] == "missing"


def test_tunnel_token_saved_on_the_nas_only(tmp_path):
    import os
    import stat

    st = ws.WebsiteStore(tmp_path, fetch=FakeNet(), web_url="http://w")
    tok = "eyJ" + "a1B2c3" * 30 + "=="
    with pytest.raises(HubHTTPError):
        st.configure({"tunnel_token": "not a token"})
    st.configure({"tunnel_token": f"docker run cloudflare/cloudflared:latest tunnel --no-autoupdate run --token {tok}"})
    f = tmp_path / "tunnel" / "token"
    assert f.read_text().strip() == tok and stat.S_IMODE(os.stat(f).st_mode) == 0o600
    v = st.view(True)
    assert v["config"]["has_tunnel_token"] and tok not in json.dumps(v)
    assert tok not in (tmp_path / "website" / "config.json").read_text()
    st.configure({"tunnel_token_clear": True})
    assert not f.exists() and not st.view(True)["config"]["has_tunnel_token"]


def test_agent_restarts_the_tunnel_when_its_token_changes(tmp_path):
    import os
    import time as _t

    from labhub.agent import Agent, AgentConfig

    class D:
        def __init__(self):
            self.calls, self.running = [], False

        def inspect(self, name):
            return {"Id": "t1", "State": {"Running": self.running}} if name == "qel-tunnel" else None

        def start(self, cid):
            self.calls.append("start")
            self.running = True

        def restart(self, cid):
            self.calls.append("restart")
            self.running = True

        def stop(self, cid):
            self.calls.append("stop")
            self.running = False

    a = Agent(AgentConfig(tmp_path, "labcontrol-hub", "http://x", "unix:///nonexistent", None))
    d = a.docker = D()
    assert a.tunnel_watch() == "" and d.calls == []                    # 還沒有 token：不動
    f = tmp_path / "data" / "tunnel" / "token"
    f.parent.mkdir(parents=True)
    f.write_text("eyJx\n")
    assert a.tunnel_watch() == "restarted"
    assert a.tunnel_watch() == ""                                       # 沒換：不動
    f.write_text("eyJy\n")
    os.utime(f, (_t.time() + 5, _t.time() + 5))
    assert a.tunnel_watch() == "restarted"
    f.unlink()
    assert a.tunnel_watch() == "stopped" and d.calls == ["restart", "restart", "stop"]
    # 控制代理剛啟動、token 已經在、tunnel 沒在跑 → 啟動
    f.write_text("eyJz\n")
    b = Agent(AgentConfig(tmp_path, "labcontrol-hub", "http://x", "unix:///nonexistent", None))
    b.docker = D()
    assert b.tunnel_watch() == "started"


class ReconcileDocker:
    """控制代理套用容器設定用的假 Docker：記下建立 / 重建了什麼。"""

    def __init__(self, tunnel=None, web_edits=False, ix_log="db"):
        mounts = [{"Destination": "/content", "Source": "/volume1/share/網站"}]
        if web_edits:
            mounts.append({"Destination": "/edits", "Source": "/volume1/share/網站/edits"})
        self.c = {
            "qel-web": {"Id": "w1", "Config": {"Image": "python:3.12-slim", "Env": ["TZ=Asia/Taipei"],
                                               "Labels": {"com.docker.compose.project": "qelplatform"}},
                        "HostConfig": {"Binds": ["/volume1/share/網站:/content:ro"]}, "Mounts": mounts,
                        "NetworkSettings": {"Networks": {"qelplatform_default": {"Aliases": ["web"]}}},
                        "State": {"Running": True}},
            "labcontrol-hub": {"Id": "h1", "Mounts": [{"Destination": "/data", "Source": "/volume1/docker/H/data"}],
                               "State": {"Running": True}},
            "qel-indexer": {"Id": "i1", "Config": {}, "HostConfig": {"LogConfig": {"Type": ix_log}},
                            "State": {"Running": False}},
        }
        if tunnel is not None:
            self.c["qel-tunnel"] = tunnel
        self.created, self.recreated, self.started, self.pulled = [], [], [], []

    def inspect(self, name):
        return self.c.get(name)

    def req(self, method, path, body=None, timeout=60):
        if path.startswith("/containers/create"):
            self.created.append((path, body))
            return 201, {"Id": "new"}
        return 200, {}

    def _ok(self, st, data, what, allow=(200, 201, 204)):
        return data

    def start(self, cid):
        self.started.append(cid)

    def remove(self, cid):
        pass

    def pull(self, image, on_line):
        self.pulled.append(image)

    def recreate(self, name, info):
        self.recreated.append((name, info))
        return "re-" + name


def test_agent_applies_container_settings_without_a_compose_rebuild(tmp_path):
    from labhub.agent import Agent, AgentConfig

    a = Agent(AgentConfig(tmp_path, "labcontrol-hub", "http://x", "unix:///nonexistent", None))
    d = a.docker = ReconcileDocker()
    assert a.reconcile_once() == ["web", "indexer"]                  # 還沒有 Tunnel token → 不建 tunnel
    mk = [b for p, b in d.created if "qel-mkdir-" in p][0]
    assert mk["HostConfig"]["Binds"] == ["/volume1/share/網站:/p"] and mk["Cmd"][-1] == "/p/edits"
    web = dict(d.recreated)["qel-web"]
    assert "/volume1/share/網站/edits:/edits" in web["HostConfig"]["Binds"]
    assert "WEBGATE_ALUMNI_ACCOUNT=ccuqel_alumnus" in web["Config"]["Env"]
    assert dict(d.recreated)["qel-indexer"]["HostConfig"]["LogConfig"]["Type"] == "json-file"
    assert "re-qel-web" in d.started and "re-qel-indexer" in d.started
    # 已經掛上 edits、但校友帳號還是舊的預設 → 換新的；自己改過的不動
    d = a.docker = ReconcileDocker(web_edits=True, ix_log="json-file")
    d.c["qel-web"]["Config"]["Env"].append("WEBGATE_ALUMNI_ACCOUNT=qelgradduated")
    assert a.reconcile_once() == ["web"]
    assert "WEBGATE_ALUMNI_ACCOUNT=ccuqel_alumnus" in dict(d.recreated)["qel-web"]["Config"]["Env"]
    d = a.docker = ReconcileDocker(web_edits=True, ix_log="json-file")
    d.c["qel-web"]["Config"]["Env"].append("WEBGATE_ALUMNI_ACCOUNT=someone")
    assert a.reconcile_once() == []
    # 有 token、沒有 tunnel 容器 → 建一個，跟網站在同一個網路
    (tmp_path / "data" / "tunnel").mkdir(parents=True)
    (tmp_path / "data" / "tunnel" / "token").write_text("eyJx\n")
    d = a.docker = ReconcileDocker(web_edits=True, ix_log="json-file")
    d.c["qel-web"]["Config"]["Env"].append("WEBGATE_ALUMNI_ACCOUNT=ccuqel_alumnus")
    assert a.reconcile_once() == ["tunnel"]
    spec = [b for p, b in d.created if "qel-tunnel" in p][0]
    assert spec["Cmd"][-2:] == ["--token-file", "/tunnel/token"] and spec["User"] == "0:0"
    assert spec["HostConfig"]["Binds"] == ["/volume1/docker/H/data/tunnel:/tunnel:ro"]
    assert "qelplatform_default" in spec["NetworkingConfig"]["EndpointsConfig"]
    # 舊的 tunnel（token 在環境變數）→ 改成讀檔
    old = {"Id": "t1", "Config": {"Cmd": ["tunnel", "--no-autoupdate", "run"], "Env": ["TUNNEL_TOKEN=eyJold", "A=1"]},
           "HostConfig": {"Binds": []}, "Mounts": [], "State": {"Running": True}}
    d = a.docker = ReconcileDocker(tunnel=old, web_edits=True, ix_log="json-file")
    d.c["qel-web"]["Config"]["Env"].append("WEBGATE_ALUMNI_ACCOUNT=ccuqel_alumnus")
    assert a.reconcile_once() == ["tunnel"]
    t = dict(d.recreated)["qel-tunnel"]
    assert "--token-file" in t["Config"]["Cmd"] and t["Config"]["Env"] == ["A=1"]
    assert t["HostConfig"]["Binds"] == ["/volume1/docker/H/data/tunnel:/tunnel:ro"]
