"""1.0.50：指定帳號（發佈者）上傳程式、程式登記（資料，不用改 Hub）、下架、公開規範。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from labhub import packages
from labhub.github_sync import guess
from labhub.platform import Platform, PlatformError
from tests.test_console import _call, hub  # noqa: F401
from tests.test_publish import plenv, zbytes  # noqa: F401


@pytest.fixture
def plat(tmp_path):
    p = Platform(tmp_path / "d", tmp_path / "f")
    yield p
    packages.set_registry({}, {})


def test_register_program_validation_and_identify(plat):
    m = plat.register_program("specfit", {"name": "光譜擬合", "app": "SpecFit", "prefixes": "SpecFit, SpFit",
                                          "github": "specfit-v"}, "alice")
    assert m["program"] and m["kind"] == "app" and m["prefixes"] == ["SpecFit", "SpFit"]
    for mid, info, msg in [
        ("specfit", {"name": "x", "prefixes": "Other"}, "已經被用了"),
        ("hub", {"name": "x", "prefixes": "Other"}, "已經被用了"),
        ("Bad Id", {"name": "x", "prefixes": "Other"}, "代號"),
        ("other", {"name": "x", "prefixes": "LabControl"}, "內建程式"),
        ("other", {"name": "x", "prefixes": "spfit"}, "已經登記給"),
        ("other", {"name": "x", "prefixes": "Spec_Fit"}, "英文字母"),
        ("other", {"name": "x", "prefixes": ""}, "至少填一個"),
        ("other", {"name": "", "prefixes": "Other"}, "名稱"),
        ("other", {"name": "x", "prefixes": "Other", "github": "hub-v"}, "已經被用了"),
        ("other", {"name": "x", "prefixes": "Other", "github": "Other"}, "-v 結尾"),
    ]:
        with pytest.raises(PlatformError, match=msg):
            plat.register_program(mid, info, "alice")
    # 認得登記的檔名前綴（安裝檔、zip、qel-module.json），不用改 Hub
    b = packages.identify(b"MZ", "SpecFit_v1.0.3_windows-setup.exe")
    assert (b["target"], b["version"], b["platform"]) == ("specfit", "1.0.3", "windows") and "光譜擬合" in b["name"]
    assert packages.identify(b"DMG", "spfit_v1.0.3_macos-arm64.dmg")["target"] == "specfit"
    z = packages.identify(zbytes({"SpecFit/qel-module.json": json.dumps({"id": "specfit", "version": "1.0.3"})}),
                          "SpecFit_v1.0.3.zip")
    assert z["target"] == "specfit" and z["kind"] == "module"
    patch = packages.identify(zbytes({"qel-module.json": json.dumps(
        {"id": "specfit-patch", "target": "specfit", "base": "1.0.2", "version": "1.0.3"})}), "p.zip")
    assert patch["partial"] and patch["target"] == "specfit"
    # qel-module.json 自稱 web → 不會被當成 Hub / 論文庫更新
    w = packages.identify(zbytes({"qel-module.json": json.dumps({"id": "evil", "version": "1.0", "kind": "web"})}), "e.zip")
    assert w["kind"] == "module"
    assert guess("SpecFit_v1.0.3.zip")["target"] == "specfit"
    assert plat.github_prefixes() == ["specfit-v"]
    # 下載頁 / 公開代號
    assert "specfit" in plat.apps() and "specfit" in plat.public_ids()
    plat.update_program("specfit", {"hidden": True}, "boss")
    assert "specfit" not in plat.apps() and "specfit" in plat.public_ids()
    with pytest.raises(PlatformError, match="至少要一個"):
        plat.update_program("specfit", {"prefixes": ""}, "boss")
    # 新的 Platform（Hub 重啟）也記得登記
    p2 = Platform(plat.data_dir, plat.files_dir)
    assert packages.identify(b"MZ", "SpecFit_v2.0_windows.exe")["target"] == "specfit"
    assert "specfit" in p2.programs()


def test_publishers_permissions(plat):
    plat.register_program("specfit", {"name": "光譜擬合", "prefixes": "SpecFit"}, "boss")
    alice, bob = {"username": "alice"}, {"username": "bob"}
    assert not plat.is_publisher(alice) and not plat.can_publish(alice, "specfit")
    plat.set_publisher("boss", "alice", ["specfit"], False)
    assert plat.can_publish(alice, "specfit") and not plat.can_publish(alice, "labcontrol")
    assert not plat.can_publish(alice, "hub") and not plat.can_register(alice)
    plat.set_publisher("boss", "bob", "*", True)
    assert plat.can_publish(bob, "labcontrol") and plat.can_publish(bob, "specfit") and plat.can_register(bob)
    assert not plat.can_publish(bob, "hub") and not plat.can_publish(bob, "paperlib") and not plat.can_publish(bob, "monitor")
    with pytest.raises(PlatformError, match="沒有「nope」"):
        plat.set_publisher("boss", "alice", ["nope"], False)
    plat.remove_publisher("boss", "alice")
    assert plat.publisher("alice") is None
    assert {a["action"] for a in plat.recent_audit()} >= {"publisher", "program"}


def test_publisher_uploads_without_hub_update(hub):  # noqa: F811
    url, state, owner, alice, ac = hub
    P = url + "/api/platform"
    # 還不是發佈者
    code, me = _call(P + "/publish", token=alice.token)
    assert code == 200 and not me["me"]["publisher"]
    exe = "SpecFit_v1.0.3_windows-setup.exe"
    assert _call(P + f"/publish/stage?filename={exe}", "POST", raw=b"MZ", token=alice.token)[0] == 403
    assert _call(P + "/publishers", token=alice.token)[0] == 403
    # 站長指定 alice：可以新增程式
    code, r = _call(P + "/publishers/alice", "PUT", {"programs": [], "can_register": True}, token=owner.token)
    assert code == 200 and r["publisher"]["can_register"]
    code, pubs = _call(P + "/publishers", token=owner.token)
    assert [p["username"] for p in pubs["publishers"]] == ["alice"] and "alice" in [u["username"] for u in pubs["users"]]
    # alice 登記新程式 → 自己登記的可以發佈
    code, r = _call(P + "/programs", "POST", {"id": "specfit", "name": "光譜擬合", "app": "SpecFit", "prefixes": "SpecFit",
                                             "description": "擬合", "note": "不用管理員"}, token=alice.token)
    assert code == 200 and r["program"]["can_publish"], r
    # 上傳 → 暫存（只有自己看得到）→ 發佈
    code, it = _call(P + f"/publish/stage?filename={exe}&size=2", "POST", raw=b"MZ", token=alice.token)
    assert code == 200 and it["target"] == "specfit" and it["platform"] == "windows", it
    code, mine = _call(P + "/publish", token=alice.token)
    assert [x["id"] for x in mine["items"]] == [it["id"]] and [p["id"] for p in mine["programs"]] == ["specfit"]
    assert _call(P + "/publish", token=owner.token)[1]["items"] == []                 # 站長的清單只有自己上傳的
    # 不能發佈的：別的程式、Hub
    code, e = _call(P + "/publish/stage?filename=LabControl_v9.9.9_windows.exe", "POST", raw=b"MZ", token=alice.token)
    assert code == 403 and "沒有權限" in e["error"]
    hubzip = zbytes({"labhub/server.py": "", "labhub/__init__.py": '__version__ = "9.9.9"'})
    code, e = _call(P + "/publish/stage?filename=hub.zip", "POST", raw=hubzip, token=alice.token)
    assert code == 403 and "站長" in e["error"]
    unknown = zbytes({"qel-module.json": json.dumps({"id": "other", "version": "1.0"})})
    code, e = _call(P + "/publish/stage?filename=o.zip", "POST", raw=unknown, token=alice.token)
    assert code == 403 and "還沒有登記" in e["error"]
    # 發佈
    code, r = _call(P + f"/publish/items/{it['id']}", "POST", {"notes": "第一版"}, token=alice.token)
    assert code == 200 and r["done"], r
    # 下載頁、自動更新、匿名下載：全部不用更新 Hub
    apps = {a["id"]: a for a in _call(url + "/get/info")[1]["apps"]}
    assert apps["specfit"]["version"] == "1.0.3" and apps["specfit"]["notes"] == "第一版"
    assert apps["specfit"]["note"] == "不用管理員"
    assert _call(url + apps["specfit"]["downloads"][0]["url"]) == (200, b"MZ")
    code, w = _call(url + "/get/watch?app=specfit&version=1.0.2&wait=0")
    assert code == 200 and w["changed"] and w["app"]["version"] == "1.0.3"
    assert _call(url + "/get/nothere/1.0/x.exe")[0] == 404
    # 同一版重傳、比線上舊 → 拒絕
    code, it2 = _call(P + f"/publish/stage?filename={exe}", "POST", raw=b"MZ2", token=alice.token)
    code, e = _call(P + f"/publish/items/{it2['id']}", "POST", token=alice.token)
    assert code == 409 and "下一個版本號" in e["error"]
    code, it3 = _call(P + "/publish/stage?filename=SpecFit_v1.0.1_windows.exe", "POST", raw=b"MZ", token=alice.token)
    code, e = _call(P + f"/publish/items/{it3['id']}", "POST", token=alice.token)
    assert code == 409 and "舊" in e["error"]
    # 別人的暫存檔碰不到
    assert _call(P + f"/publish/items/{it3['id']}", "DELETE", token=alice.token)[0] == 200
    # 程式 zip（qel-module.json）＋ 同一版補 macOS
    z = zbytes({"SpecFit/qel-module.json": json.dumps({"id": "specfit", "version": "1.1", "notes": "zip 說明"})})
    code, iz = _call(P + "/publish/stage?filename=SpecFit_v1.1.zip", "POST", raw=z, token=alice.token)
    assert code == 200 and iz["notes"] == "zip 說明"
    assert _call(P + f"/publish/items/{iz['id']}", "POST", token=alice.token)[0] == 200
    apps = {a["id"]: a for a in _call(url + "/get/info")[1]["apps"]}
    assert apps["specfit"]["version"] == "1.1" and apps["specfit"]["code"]["version"] == "1.1"
    # 修改登記：發佈者（能新增、能發佈）可以；刪除登記只有站長，且要先下架
    code, r = _call(P + "/programs/specfit", "PUT", {"description": "新說明"}, token=alice.token)
    assert code == 200 and r["program"]["description"] == "新說明"
    assert _call(P + "/programs/specfit", "DELETE", token=alice.token)[0] == 403
    code, e = _call(P + "/programs/specfit", "DELETE", token=owner.token)
    assert code == 409 and "下架" in e["error"]
    # 下架（站長）→ 回到上一個仍在線上的版本
    assert _call(P + "/modules/specfit/1.1", "DELETE", token=alice.token)[0] == 403
    code, r = _call(P + "/modules/specfit/1.1", "DELETE", token=owner.token)
    assert code == 200 and r["moved_to"].startswith("modules_removed/specfit/1.1-")
    apps = {a["id"]: a for a in _call(url + "/get/info")[1]["apps"]}
    assert apps["specfit"]["version"] == "1.0.3"
    assert _call(P + "/modules/hub/1.0", "DELETE", token=owner.token)[0] == 400
    # 取消發佈者 → 不能再上傳
    assert _call(P + "/publishers/alice", "DELETE", token=owner.token)[0] == 200
    assert _call(P + f"/publish/stage?filename={exe}", "POST", raw=b"MZ", token=alice.token)[0] == 403
    audit = [a["action"] for a in state.platform.recent_audit(200)]
    assert {"publisher", "program", "publish", "unrelease"} <= set(audit)


def test_publish_page_nav_and_spec(hub):  # noqa: F811
    url, state, owner, alice, ac = hub
    code, page = _call(url + "/publish", token=alice.token)
    assert code == 200 and "發佈程式".encode() in page and b'href="/publish"' not in page   # 不是發佈者：沒有導覽項目
    state.platform.set_publisher("admin", "alice", ["labcontrol"], False)
    code, page = _call(url + "/portal", token=alice.token)
    assert b'href="/publish"' in page
    code, spec = _call(url + "/publish/spec.md", token=alice.token)
    assert code == 200 and "公開更新規範".encode() in spec and "qel-module.json".encode() in spec
    # 站長在「發佈程式」頁不能更新 Hub（請到控制台）
    hubzip = zbytes({"labhub/server.py": "", "labhub/__init__.py": '__version__ = "9.9.9"'})
    code, e = _call(url + "/api/platform/publish/stage?filename=hub.zip", "POST", raw=hubzip, token=owner.token)
    assert code == 400 and "控制台" in e["error"]


def test_github_release_for_registered_program(tmp_path, monkeypatch):
    import threading

    from labhub.server import Config, make_server
    from tests import fake_paperlib
    from tests.test_113 import _fake_github

    assets = {"SpecFit_v1.2_windows-setup.exe": b"MZ" + b"s" * 100}
    gsrv, gurl, hits = _fake_github(assets, {"specfit-v1.2": list(assets)}, {"specfit-v1.2": "- 新增 S31"})
    monkeypatch.setenv("LABHUB_GITHUB_API", gurl)
    monkeypatch.setenv("LABHUB_GITHUB_REPO", "o/r")
    psrv, _, purl = fake_paperlib.start()
    srv, state = make_server(Config(tmp_path / "hub", token="t", paperlib_url=purl, agent_url="http://127.0.0.1:9"),
                             "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        state.platform.register_program("specfit", {"name": "光譜擬合", "prefixes": "SpecFit", "github": "specfit-v"}, "boss")
        gh = state.console.github
        assert [r["tag"] for r in gh.latest(force=True)] == ["specfit-v1.2"]
        job = gh.fetch("boss", publish=True, wait=True)
        assert all(f["status"].startswith("✔") for f in job["files"]), job
        m = state.platform.modules()["specfit"]
        assert m["versions"][0]["version"] == "1.2" and m["versions"][0]["notes"] == "- 新增 S31"
    finally:
        srv.shutdown()
        psrv.shutdown()
        gsrv.shutdown()
        packages.set_registry({}, {})


def test_github_auto_never_publishes_hub(tmp_path, monkeypatch):
    """1.0.51：repo 有協作者時，GitHub 上的 Hub 更新在自動模式只下載到暫存，等站長按發佈。"""
    import threading

    from labhub.server import Config, make_server
    from tests import fake_paperlib
    from tests.test_113 import _fake_github

    hubzip = zbytes({"labhub/server.py": "", "labhub/__init__.py": '__version__ = "9.9.9"'})
    assets = {"LabControlHub_v9.9.9.zip": hubzip, "LabLogViewer_v1.0.12_windows-setup.exe": b"MZ" + b"z" * 50}
    tags = {"hub-v9.9.9": ["LabControlHub_v9.9.9.zip"], "lablogviewer-v1.0.12": ["LabLogViewer_v1.0.12_windows-setup.exe"]}
    gsrv, gurl, hits = _fake_github(assets, tags)
    monkeypatch.setenv("LABHUB_GITHUB_API", gurl)
    monkeypatch.setenv("LABHUB_GITHUB_REPO", "o/r")
    psrv, _, purl = fake_paperlib.start()
    srv, state = make_server(Config(tmp_path / "hub", token="t", paperlib_url=purl, agent_url="http://127.0.0.1:9"),
                             "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        gh = state.console.github
        gh._save_cfg(auto=True, auto_by="boss")
        gh.auto_once()
        st = {f["name"]: f["status"] for f in gh.job_view()["files"]}
        assert st["LabLogViewer_v1.0.12_windows-setup.exe"].startswith("✔")
        assert "站長" in st["LabControlHub_v9.9.9.zip"]
        hub_items = [it for it in state.console.items() if it.get("target") == "hub"]
        assert len(hub_items) == 1 and not hub_items[0].get("done")
        gh._save_cfg(auto=False)
    finally:
        srv.shutdown()
        psrv.shutdown()
        gsrv.shutdown()


def test_identify_big_installer_does_not_read_whole_file(tmp_path, monkeypatch):
    """1.0.55：檔名有版本號的安裝檔不整個讀進記憶體（以前 .dmg 180 MB 讀進來，NAS 上的 Hub 被砍掉一直重開）。"""
    from labhub import packages

    f = tmp_path / "QELApp_v0.2.2_macos-x86_64.dmg"
    f.write_bytes(b"x" * 1024)
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(AssertionError("read whole file")))
    info = packages.identify(f, f.name)
    assert (info["target"], info["version"], info["platform"]) == ("qelapp", "0.2.2", "macos")


def test_github_auto_skips_file_that_killed_the_hub(tmp_path):
    """1.0.55：處理某個檔時 Hub 被砍掉（inflight 留著）→ 下次自動模式先跳過那個檔，不會一直重開。"""
    from labhub.github_sync import GithubSync

    class C:
        dir = tmp_path
    g = GithubSync.__new__(GithubSync)
    g.cfg_path = tmp_path / "github.json"
    g._save_cfg(inflight={"name": "QELApp_v0.2.2_macos-x86_64.dmg", "t": 1.0}, auto=True)
    g._skip_crashed()
    cfg = g.config()
    assert cfg.get("inflight") is None and "QELApp_v0.2.2_macos-x86_64.dmg" in cfg["failed"]
    assert "中斷" in cfg["last_auto_result"]


def test_github_fetch_twice_at_once_runs_one_job(tmp_path):
    """1.0.57：自動模式和站長按「取得新版」同時開始 → 只跑一個下載（以前兩個寫同一個 .part，No such file）。"""
    import threading
    import time as _t

    from labhub.github_sync import GithubSync

    class C:
        dir = tmp_path / "staging"
    C.dir.mkdir()
    g = GithubSync.__new__(GithubSync)
    g.console, g.lock, g.job, g.cfg_path = C, threading.Lock(), None, tmp_path / "github.json"
    g.on_bytes = None
    runs = []
    g.latest = lambda force=False: (_t.sleep(0.3), {})[1]
    g.wanted = lambda rel: [{"name": "QELApp_v0.2.3_macos-arm64.dmg", "size": 3, "url": "u"}]
    g._run = lambda job, files: (runs.append(job["id"]), job.update(done=True))
    out = []
    ts = [threading.Thread(target=lambda: out.append(g.fetch("x", wait=True))) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(runs) == 1


def test_github_fetch_button_returns_before_github_answers(tmp_path):
    """1.0.59：按「下載並發佈」馬上回應；查 GitHub、比對都在背景做，錯誤寫在工作訊息裡。"""
    import threading
    import time as _t

    from labhub.github_sync import GithubError, GithubSync

    class C:
        dir = tmp_path / "staging"
    C.dir.mkdir()
    g = GithubSync.__new__(GithubSync)
    g.console, g.lock, g.job, g.cfg_path = C, threading.Lock(), None, tmp_path / "github.json"
    g.on_bytes = None
    g.latest = lambda force=False: (_t.sleep(0.5), {})[1]
    g.wanted = lambda rel: [{"name": "QELApp_v0.3.0_macos-arm64.dmg", "size": 3, "url": "u"}]
    g._run = lambda job, files: job.update(done=True, message="1 / 1 個檔案完成")
    t0 = _t.time()
    j = g.fetch("x")
    assert _t.time() - t0 < 0.3 and j["id"] == "starting" and not j["done"]
    t0 = _t.time()
    while not g.job_view()["done"] and _t.time() - t0 < 5:
        _t.sleep(0.05)
    assert g.job_view()["message"] == "1 / 1 個檔案完成"

    def boom(force=False):
        raise GithubError("連不到 GitHub")
    g.latest = boom
    g.fetch("x")
    t0 = _t.time()
    while not g.job_view()["done"] and _t.time() - t0 < 5:
        _t.sleep(0.05)
    assert g.job_view()["message"] == "❌ 連不到 GitHub"
