"""1.0.67：實驗室網站的對外入口（qel-web）：網站畫面、NAS 的網站內容、登入、論文壁報書目與下載。

外網只碰得到入口；Hub 只接受入口轉來的登入三個網址，裝置 token 從外網不算數。"""
from __future__ import annotations

import io
import json
import threading
import time
import urllib.error
import urllib.request
import zipfile

import pytest

from labhub import webgate


def _open(url, method="GET", body=None, headers=None):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=15) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


def _site_zip(path, version, marker):
    path.mkdir(parents=True, exist_ok=True)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("qel-module.json", json.dumps({"id": "qelweb", "version": version}))
        z.writestr("dist/index.html", f"<!doctype html><title>QEL</title>{marker}")
        z.writestr("dist/assets/app-abc123.js", "console.log(1)")
        z.writestr("dist/favicon.svg", "<svg/>")
    (path / f"QELWebsite_v{version}.zip").write_bytes(b.getvalue())


@pytest.fixture()
def env(tmp_path):
    from labhub.server import Config, make_server
    from tests import fake_paperlib

    psrv, _, purl = fake_paperlib.start()
    hub_srv, state = make_server(Config(tmp_path / "hub", token="dev", paperlib_url=purl), "127.0.0.1", 0)
    threading.Thread(target=hub_srv.serve_forever, daemon=True).start()
    hub_url = f"http://127.0.0.1:{hub_srv.server_address[1]}"
    secret_file = tmp_path / "hub" / "web" / "gate_secret"
    webgate.gate_secret(tmp_path / "hub")
    content = tmp_path / "content"
    (content / "site" / "people").mkdir(parents=True)
    (content / "site" / "content.json").write_text(json.dumps({"format": "qel-site-content", "version": 1}),
                                                  encoding="utf-8")
    (content / "site" / "people" / "a.png").write_bytes(b"\x89PNG")
    (content / "site" / "public" / "people" / "alumni").mkdir(parents=True)
    (content / "site" / "public" / "people" / "alumni" / "alumni-photo-01.png").write_bytes(b"\x89PNG real")
    (content / "site" / "public" / "favicon.svg").write_bytes(b"<svg>nas</svg>")
    lib = content / "library"
    (lib / "論文" / "碩士").mkdir(parents=True)
    (lib / "論文" / "博士").mkdir(parents=True)
    (lib / "壁報").mkdir(parents=True)
    (lib / "論文" / "碩士" / "2023-06_王小明_YIG 磁振子耦合.pdf").write_bytes(b"%PDF-1.4 thesis")
    (lib / "論文" / "博士" / "2021_李大華_非厄米例外點.pdf").write_bytes(b"%PDF-1.4 phd")
    (lib / "論文" / "沒有學位的.pdf").write_bytes(b"%PDF")
    (lib / "壁報" / "2024_陳同學_年會壁報.pdf").write_bytes(b"%PDF poster")
    (lib / "壁報" / "2022_藏起來_不要列.pdf").write_bytes(b"%PDF")
    (lib / "library.json").write_text(json.dumps({"files": {
        "壁報/2022_藏起來_不要列.pdf": {"hidden": True},
        "論文/博士/2021_李大華_非厄米例外點.pdf": {"title": "非厄米系統的例外點"}}}), encoding="utf-8")
    site = webgate.Site(tmp_path / "hub" / "modules" / "qelweb", tmp_path / "cache")
    _site_zip(tmp_path / "hub" / "modules" / "qelweb" / "0.1.0", "0.1.0", "v010")
    gate = webgate.Gate(hub_url, site, content, secret_file)
    gsrv = webgate.make_server(gate, "127.0.0.1", 0)
    threading.Thread(target=gsrv.serve_forever, daemon=True).start()
    gurl = f"http://127.0.0.1:{gsrv.server_address[1]}"
    yield {"hub": hub_url, "gate": gurl, "tmp": tmp_path, "site": site, "gateobj": gate, "state": state}
    gsrv.shutdown()
    hub_srv.shutdown()
    psrv.shutdown()


def test_site_pages_and_content_from_the_nas(env):
    g = env["gate"]
    st, hd, body = _open(g + "/")
    assert st == 200 and b"v010" in body and hd["Cache-Control"] == "no-cache"
    st, hd, _ = _open(g + "/assets/app-abc123.js")
    assert st == 200 and "immutable" in hd["Cache-Control"]
    st, _, body = _open(g + "/people/some-page")                   # 單頁網站：其他網址給 index.html
    assert st == 200 and b"v010" in body
    assert _open(g + "/assets/missing.js")[0] == 404
    # NAS 的 site/public/ 蓋過網站裡的同名檔（照片不放在 repo）
    st, _, body = _open(g + "/people/alumni/alumni-photo-01.png")
    assert st == 200 and body == b"\x89PNG real"
    assert _open(g + "/favicon.svg")[2] == b"<svg>nas</svg>"
    st, _, body = _open(g + "/site-content/content.json")
    assert st == 200 and json.loads(body)["format"] == "qel-site-content"
    assert _open(g + "/site-content/people/a.png")[0] == 200
    for bad in ("/site-content/../library/library.json", "/site-content/%2e%2e/library/library.json",
                "/site-content/.hidden", "/site-content/people/../../library/library.json"):
        assert _open(g + bad)[0] == 404, bad
    st, _, body = _open(g + "/api/v1/health")
    assert st == 200 and json.loads(body)["service"] == "qel-lab-academy"
    # 新版網站：自動換
    _site_zip(env["tmp"] / "hub" / "modules" / "qelweb" / "0.2.0", "0.2.0", "v020")
    env["site"]._at = 0
    assert b"v020" in _open(g + "/")[2]


def test_library_bibliography_is_public_and_files_need_login(env):
    g = env["gate"]
    st, _, body = _open(g + "/api/web/library")
    lib = json.loads(body)
    assert st == 200 and lib["format"] == "qel-approved-thesis-bibliography" and lib["version"] == 1
    recs = {r["author"]: r for r in lib["records"]}
    assert set(recs) == {"王小明", "李大華"}                                 # 沒有學位的不列
    m = recs["王小明"]
    assert m["degree"] == "master" and m["date"] == "2023-06" and m["title"] == "YIG 磁振子耦合"
    assert sorted(m) == ["author", "consentedAt", "date", "degree", "id", "publishedAt", "title"]  # 網站要的欄位
    assert recs["李大華"]["degree"] == "doctorate" and recs["李大華"]["title"] == "非厄米系統的例外點"
    assert [p["author"] for p in lib["posters"]] == ["陳同學"]                # 隱藏的不列
    f = lib["files"][m["id"]]
    assert f["url"] == f"/api/web/library/{m['id']}" and f["bytes"] == len(b"%PDF-1.4 thesis")
    # 沒登入不能下載
    st, _, body = _open(g + f["url"])
    assert st == 401 and "登入" in json.loads(body)["error"]
    req = urllib.request.Request(g + f["url"], headers={"Accept": "text/html"})        # 從網頁點：先去登入

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    with pytest.raises(urllib.error.HTTPError) as e:
        opener.open(req, timeout=10)
    assert e.value.code == 302 and e.value.headers["Location"] == "/login?next=%2Fapi%2Fweb%2Flibrary%2F" + m["id"]
    # 登入（實驗室帳號）
    st, hd, body = _open(g + "/api/web/login", "POST", {"username": "alice", "password": "alicepw"})
    d = json.loads(body)
    assert st == 200 and d["ok"] and d["user"]["username"] == "alice" and "token" not in d
    cookie = hd["Set-Cookie"].split(";", 1)[0]
    assert cookie.startswith("labhub_token=u_") and "HttpOnly" in hd["Set-Cookie"]
    st, _, body = _open(g + "/api/web/me", headers={"Cookie": cookie})
    assert st == 200 and json.loads(body)["user"]["username"] == "alice"
    st, hd, body = _open(g + f["url"], headers={"Cookie": cookie})
    assert st == 200 and body == b"%PDF-1.4 thesis" and "no-store" in hd["Cache-Control"]
    assert hd["Content-Type"] == "application/pdf"
    assert _open(g + "/api/web/library/0123456789abcdef", headers={"Cookie": cookie})[0] == 404
    # 登出
    st, hd, _ = _open(g + "/api/web/logout", "POST", {}, headers={"Cookie": cookie})
    assert st == 200 and "Max-Age=0" in hd["Set-Cookie"]
    assert _open(g + "/api/web/me", headers={"Cookie": cookie})[0] == 401


def test_wrong_password_and_lockout_use_the_visitors_ip(env):
    g = env["gate"]
    gate = env["gateobj"]
    gate.trust = [__import__("ipaddress").ip_network("127.0.0.0/8")]    # 測試：本機當成 Cloudflare
    st, _, body = _open(g + "/api/web/login", "POST", {"username": "alice", "password": "wrong"},
                        headers={"CF-Connecting-IP": "203.0.113.7"})
    assert st == 401 and json.loads(body)["reason"] == "invalid"
    for _ in range(6):
        st, _, body = _open(g + "/api/web/login", "POST", {"username": "alice", "password": "wrong"},
                            headers={"CF-Connecting-IP": "203.0.113.7"})
    assert st == 429 and json.loads(body)["reason"] == "locked"
    # 另一個訪客（另一個 IP）不受影響
    st, _, body = _open(g + "/api/web/login", "POST", {"username": "alice", "password": "alicepw"},
                        headers={"CF-Connecting-IP": "198.51.100.9"})
    assert st == 200


def test_hub_rejects_everything_else_from_the_gate(env):
    h = env["hub"]
    sec = webgate.gate_secret(env["tmp"] / "hub")
    gh = {"X-QEL-Gate": sec, "X-QEL-Client-IP": "203.0.113.7"}
    # 入口轉來的：只有登入三個網址可以用
    assert _open(h + "/api/platform/status", headers=gh)[0] == 403
    assert _open(h + "/api/netusage", headers=gh)[0] == 403
    assert _open(h + "/api/console/status", headers=gh)[0] == 403
    # 密碼不對：一律拒絕
    assert _open(h + "/api/platform/me", headers={"X-QEL-Gate": "x" * 64})[0] == 403
    # 裝置 token 從外網不算數
    assert _open(h + "/api/platform/me", headers={**gh, "Authorization": "Bearer dev"})[0] == 401
    # 入口本身也不會轉送別的 Hub 網址
    g = env["gate"]
    assert _open(g + "/api/platform/status")[0] == 404
    assert _open(g + "/api/nodes")[0] == 404
    with pytest.raises(ValueError):
        env["gateobj"].hub_call("GET", "/api/platform/status", "1.2.3.4")
    # 一般內網連 Hub 照舊
    assert _open(h + "/api/platform/me", headers={"Authorization": "Bearer dev"})[0] == 200


def test_untrusted_sender_cannot_fake_the_visitor_ip():
    g = webgate.Gate("http://x", None, __import__("pathlib").Path("/nonexistent"), __import__("pathlib").Path("/x"))
    assert g.client_ip("192.168.50.30", {"CF-Connecting-IP": "1.2.3.4"}) == "192.168.50.30"     # 內網直接連：不信
    assert g.client_ip("172.18.0.5", {"CF-Connecting-IP": "1.2.3.4"}) == "1.2.3.4"              # cloudflared 容器
    assert g.client_ip("172.18.0.5", {"CF-Connecting-IP": "not-an-ip"}) == "172.18.0.5"


def test_file_names_to_bibliography():
    assert webgate.parse_name("2023-06_王小明_YIG 磁振子_耦合") == {"date": "2023-06", "author": "王小明",
                                                                 "title": "YIG 磁振子_耦合"}
    assert webgate.parse_name("隨便的檔名")["date"] == ""
    assert webgate._date_ok("2024-02-29") and not webgate._date_ok("2023-02-29") and not webgate._date_ok("2023-13")
    t = time.time()
    assert webgate._iso(t).endswith("Z") and len(webgate._iso(t)) == 24
