"""1.0.71：實驗室網站的資料（個人設定、頭像、成員名單、畢業轉校友、校友卡片與還原）——存在 NAS 的 edits/。"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from labhub import webgate
from labhub.webdata import DataError, WebData

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def _content(root):
    def rec(i, name, group):
        prof = {"name": {"zh-TW": name, "en": name}, "role": {"zh-TW": "", "en": ""}}
        return {"id": i, "group": group, "state": "verified", "visible": True, "displayOrder": 0,
                "content": {"zh-TW": prof, "en": prof}}
    (root / "site").mkdir(parents=True, exist_ok=True)
    (root / "site" / "content.json").write_text(json.dumps({
        "format": "qel-site-content", "version": 1,
        "currentMembers": [rec("member-甲", "成員甲", "master-student"), rec("member-alice", "Alice", "phd-student"),
                           rec("member-乙", "成員乙", "undergraduate")],
        "alumniMembers": [rec("member-校友甲", "校友甲", "alumni")]}, ensure_ascii=False), encoding="utf-8")


def _draft(**kw):
    d = {"name": "成員甲", "englishName": "", "stage": "master-student", "program": "", "bio": "", "interests": "",
         "email": "", "website": "", "github": "", "joinedYear": "", "graduatedYear": "", "avatar": "",
         "visible": {"avatar": True, "bio": True, "interests": True, "email": False, "links": False, "years": False}}
    d.update(kw)
    return d


@pytest.fixture()
def data(tmp_path):
    _content(tmp_path / "content")
    (tmp_path / "edits").mkdir()
    return WebData(tmp_path / "edits", tmp_path / "content")


ALICE = {"username": "alice", "display_name": "Alice", "owner": False}
ADMIN = {"username": "admin", "display_name": "站長", "owner": True}
NEW = {"username": "newbie", "display_name": "新同學", "owner": False}
ALUM = {"username": "ccuqel_alumnus", "display_name": "校友", "owner": False}


def test_accounts_link_to_cards_and_get_roles(data):
    r = data.roster()
    assert [p["id"] for p in r["people"]] == ["member-甲", "member-alice", "member-乙"] and r["revision"] == 0
    w = data.who(ALICE)                                           # 名字一樣 → 自動綁上
    assert w == {"role": "member", "card": "member-alice", "status": "active"}
    assert data.roster()["people"][1]["account"] == "alice" and data.audit_tail()[0]["action"] == "link"
    assert data.who(ADMIN)["role"] == "owner" and data.who(ADMIN)["card"] is None
    assert data.who(ALUM)["role"] == "alumni"
    assert data.who(NEW) == {"role": "member", "card": None, "status": "active"}
    # 同名兩張卡片 → 不猜
    assert data.who({"username": "x", "display_name": "沒有這個人", "owner": False})["card"] is None


def test_profiles_new_members_and_public_view(data):
    w = data.who(ALICE)
    assert data.profile_get(ALICE, w)["record"] is None
    out = data.profile_put(ALICE, w, 0, _draft(name="Alice 改", email="a@example.org", bio="簡介",
                                               visible={**_draft()["visible"], "email": False}))
    assert out["record"]["revision"] == 1 and out["card"] == "member-alice"
    with pytest.raises(DataError) as e:                            # 舊版本號 → 衝突
        data.profile_put(ALICE, w, 0, _draft())
    assert e.value.code == 409
    for bad in (_draft(name=""), _draft(stage="boss"), _draft(email="nope"), _draft(website="http://x.org"),
                _draft(joinedYear="2025", graduatedYear="2020"), _draft(avatar="https://evil/x.png"),
                _draft(avatar="/api/web/media/missing-0000000000000000.png")):
        with pytest.raises(DataError):
            data.profile_put(ALICE, w, 1, bad)
    # 頭像
    with pytest.raises(DataError):
        data.avatar_put(ALICE, w, b"GIF89a")
    url = data.avatar_put(ALICE, w, PNG)
    assert url.startswith("/api/web/media/") and data.media(url.rsplit("/", 1)[1]).read_bytes() == PNG
    data.profile_put(ALICE, w, 1, _draft(name="Alice 改", avatar=url))
    # 新成員：第一次存就有卡片
    wn = data.who(NEW)
    out = data.profile_put(NEW, wn, 0, _draft(name="新同學", stage="undergraduate"))
    card = out["card"]
    assert card.startswith("m-") and data.who(NEW)["card"] == card
    pub = data.public()
    assert card in pub["added"] and pub["profiles"]["member-alice"]["data"]["avatar"] == url
    assert pub["profiles"]["member-alice"]["data"]["email"] == ""          # 沒勾公開 → 不給
    assert '"account"' not in json.dumps(pub) and "a@example.org" not in json.dumps(pub)
    # 校友帳號不能改個人設定
    with pytest.raises(DataError):
        data.profile_put(ALUM, data.who(ALUM), 0, _draft())


def test_roster_rules_graduation_and_staff_seats(data):
    data.who(ALICE)
    r = data.roster()
    member_w = data.who(ALICE)
    with pytest.raises(DataError) as e:
        data.roster_put(ALICE, member_w, r["revision"], r["people"])
    assert e.value.code == 403
    owner_w = data.who(ADMIN)
    people = [dict(p) for p in r["people"]]
    people[0]["role"] = "staff"
    people[0]["account"] = "staffer"
    out = data.roster_put(ADMIN, owner_w, r["revision"], people)
    assert out["revision"] == r["revision"] + 1
    with pytest.raises(DataError) as e:                            # 舊版本號
        data.roster_put(ADMIN, owner_w, r["revision"], people)
    assert e.value.code == 409
    staff_w = data.who({"username": "staffer", "display_name": "", "owner": False})
    assert staff_w["role"] == "staff" and data.is_staff(staff_w)
    cur = data.roster()
    p2 = [dict(p) for p in cur["people"]]
    p2[1]["status"] = "alumni"                                    # 工作人員可以讓一般成員畢業
    out = data.roster_put({"username": "staffer"}, staff_w, cur["revision"], p2)
    alice = next(p for p in out["people"] if p["id"] == "member-alice")
    assert alice["status"] == "alumni" and alice["announcementEmail"] is False
    assert data.who(ALICE)["status"] == "alumni" and "member-alice" in data.alumni_ids()
    assert data.public()["status"]["member-alice"] == "alumni"
    cur = data.roster()
    p3 = [dict(p) for p in cur["people"]]
    p3[2]["role"] = "staff"                                       # 工作人員不能指定工作人員
    with pytest.raises(DataError) as e:
        data.roster_put({"username": "staffer"}, staff_w, cur["revision"], p3)
    assert e.value.code == 403
    for bad in (p3[:2], [dict(p3[0], id="../x")] + p3[1:], p3 + [dict(p3[0])],
                [dict(p3[0], account="ccuqel_alumnus")] + p3[1:]):
        with pytest.raises(DataError):
            data.roster_put(ADMIN, owner_w, cur["revision"], bad)
    p4 = [dict(p) for p in cur["people"]] + [dict(p, id=f"x{i}", account="", name=f"x{i}") for i, p in
                                            enumerate([cur["people"][2]] * 30)]
    with pytest.raises(DataError) as e:
        data.roster_put(ADMIN, owner_w, cur["revision"], p4)
    assert e.value.reason == "seats"


def test_alumni_cards_need_approval_keep_versions_and_staff_restore(data):
    aw, ow = data.who(ALUM), data.who(ADMIN)
    with pytest.raises(DataError):
        data.alumni_view(data.who(ALICE))
    v = data.alumni_view(aw)
    assert v["ids"] == ["member-校友甲"] and v["cards"] == {} and v["needsApproval"]
    f1 = {"photo": "", "tag": "愛喝咖啡", "graduatedYear": "2024", "now": "示範公司",
          "links": [{"label": "", "url": "https://example.org/me"}]}
    # 校友帳號改的 → 待核准，還沒公開
    r = data.alumni_put(ALUM, aw, "member-校友甲", f1, 0)
    assert r["pending"] and r["entry"]["version"] == 0 and r["entry"]["pending"]["fields"] == f1
    assert "member-校友甲" not in data.public()["alumni"] and data.alumni_pending() == 1
    with pytest.raises(DataError):
        data.alumni_review(ALUM, aw, "member-校友甲", True)         # 校友帳號不能核准自己的
    e = data.alumni_review(ADMIN, ow, "member-校友甲", True)["entry"]
    assert e["version"] == 1 and e["current"] == f1 and "pending" not in e and "核准" in e["by"]
    assert data.public()["alumni"]["member-校友甲"]["tag"] == "愛喝咖啡" and data.alumni_pending() == 0
    # 再改 → 退回 → 公開的不變
    data.alumni_put(ALUM, aw, "member-校友甲", dict(f1, tag="亂改"), 1)
    e = data.alumni_review(ADMIN, ow, "member-校友甲", False)["entry"]
    assert e["current"]["tag"] == "愛喝咖啡" and "pending" not in e and e["version"] == 1
    with pytest.raises(DataError):
        data.alumni_review(ADMIN, ow, "member-校友甲", False)       # 沒有待核准的
    # 工作人員自己改 → 直接公開，舊版留著
    e = data.alumni_put(ADMIN, ow, "member-校友甲", dict(f1, tag="改了"), 1)["entry"]
    assert e["version"] == 2 and e["versions"][0]["fields"]["tag"] == "愛喝咖啡"
    with pytest.raises(DataError) as x:
        data.alumni_put(ALUM, aw, "member-校友甲", f1, 1)
    assert x.value.code == 409
    for bad in (dict(f1, tag="字" * 31), dict(f1, graduatedYear="1990"), dict(f1, links=[{"url": "javascript:x"}]),
                dict(f1, links=[{"url": "https://a.org"}] * 4)):
        with pytest.raises(DataError):
            data.alumni_put(ALUM, aw, "member-校友甲", bad, 2)
    with pytest.raises(DataError):
        data.alumni_put(ALUM, aw, "member-甲", f1, 0)              # 不是校友卡片
    with pytest.raises(DataError):
        data.alumni_restore(ALUM, aw, "member-校友甲", e["versions"][0]["at"])   # 校友帳號不能還原
    data.alumni_put(ALUM, aw, "member-校友甲", dict(f1, tag="待審"), 2)       # 還原不會丟掉待核准的
    e = data.alumni_restore(ADMIN, ow, "member-校友甲", e["versions"][0]["at"])["entry"]
    assert e["current"]["tag"] == "愛喝咖啡" and e["version"] == 3 and e["versions"][0]["fields"]["tag"] == "改了"
    assert e["pending"]["fields"]["tag"] == "待審"
    assert data.public()["alumni"]["member-校友甲"]["tag"] == "愛喝咖啡"


def test_accounts_can_be_any_lab_username(data):
    ow = data.who(ADMIN)
    r = data.roster()
    people = [dict(p) for p in r["people"]]
    people[0]["account"] = "テスト利用者"
    people[1]["account"] = "王小明"
    out = data.roster_put(ADMIN, ow, r["revision"], people)
    assert [p["account"] for p in out["people"][:2]] == ["テスト利用者", "王小明"]
    assert data.who({"username": "テスト利用者", "display_name": "", "owner": False})["card"] == "member-甲"
    for bad in ("有 空白", "a/b", "<x>"):
        r = data.roster()
        people = [dict(p) for p in r["people"]]
        people[2]["account"] = bad
        with pytest.raises(DataError):
            data.roster_put(ADMIN, ow, r["revision"], people)


def test_nothing_is_written_when_edits_is_not_mounted(tmp_path):
    _content(tmp_path / "content")
    d = WebData(tmp_path / "missing", tmp_path / "content")
    assert not d.writable()
    with pytest.raises(DataError) as e:
        d.profile_put(NEW, d.who(NEW), 0, _draft(name="新同學"))
    assert e.value.code == 503 and not (tmp_path / "missing").exists()


# ---------------------------------------------------------------------------------------------- 經過 qel-web
def _req(url, method="GET", body=None, cookie="", raw=None, ctype="application/json", origin=""):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    h = {"Content-Type": ctype}
    if cookie:
        h["Cookie"] = cookie
    if origin:
        h["Origin"] = origin
    req = urllib.request.Request(url, method=method, data=data, headers=h)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=15) as r:
            raw_body = r.read()
            try:
                return r.status, dict(r.headers), json.loads(raw_body or b"{}")
            except ValueError:
                return r.status, dict(r.headers), raw_body
    except urllib.error.HTTPError as e:
        try:
            return e.code, dict(e.headers or {}), json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}, {}


@pytest.fixture()
def site(tmp_path):
    from labhub.server import Config, make_server
    from tests import fake_paperlib

    psrv, pstate, purl = fake_paperlib.start()
    pstate.users[5] = {"id": 5, "username": "ccuqel_alumnus", "display_name": "校友共用", "role": "member", "owner": 0,
                       "disabled": 0, "pw": "alumpw", "email": "", "totp": None}
    hub_srv, _ = make_server(Config(tmp_path / "hub", token="dev", paperlib_url=purl), "127.0.0.1", 0)
    threading.Thread(target=hub_srv.serve_forever, daemon=True).start()
    hub_url = f"http://127.0.0.1:{hub_srv.server_address[1]}"
    webgate.gate_secret(tmp_path / "hub")
    _content(tmp_path / "content")
    (tmp_path / "edits").mkdir()
    gate = webgate.Gate(hub_url, webgate.Site(tmp_path / "mods", tmp_path / "cache"), tmp_path / "content",
                        tmp_path / "hub" / "web" / "gate_secret", edits=tmp_path / "edits")
    gsrv = webgate.make_server(gate, "127.0.0.1", 0)
    threading.Thread(target=gsrv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{gsrv.server_address[1]}"
    gsrv.shutdown()
    hub_srv.shutdown()
    psrv.shutdown()


def _login(g, user, pw):
    st, hd, d = _req(g + "/api/web/login", "POST", {"username": user, "password": pw})
    return st, d, hd.get("Set-Cookie", "").split(";")[0]


def test_http_flow_profile_roles_and_graduation(site):
    g = site
    assert _req(g + "/api/web/profile")[0] == 401
    assert _req(g + "/api/web/people")[2]["profiles"] == {}
    st, d, ck = _login(g, "alice", "alicepw")
    assert st == 200 and d["user"]["role"] == "member" and d["user"]["card"] == "member-alice"
    assert _req(g + "/api/web/me", cookie=ck)[2]["user"]["card"] == "member-alice"
    st, _, d = _req(g + "/api/web/profile", cookie=ck)
    assert st == 200 and d["card"] == "member-alice" and d["record"] is None and d["writable"]
    st, _, up = _req(g + "/api/web/profile/avatar", "POST", cookie=ck, raw=PNG, ctype="image/png")
    assert st == 200 and up["url"].startswith("/api/web/media/")
    st, hd, _ = _req(g + up["url"])
    assert st == 200 and "immutable" in hd["Cache-Control"]
    # 別的網站送來的修改 → 拒絕
    assert _req(g + "/api/web/profile", "PUT", {"revision": 0, "data": _draft(name="Alice")}, ck,
                origin="https://evil.example")[0] == 403
    st, _, d = _req(g + "/api/web/profile", "PUT", {"revision": 0, "data": _draft(name="Alice", avatar=up["url"])}, ck)
    assert st == 200 and d["record"]["revision"] == 1
    assert _req(g + "/api/web/people")[2]["profiles"]["member-alice"]["data"]["avatar"] == up["url"]
    # 一般成員不能管名單
    assert _req(g + "/api/web/roster", cookie=ck)[0] == 403
    # 站長：讓 Alice 畢業 → Alice 不能再登入網站
    st, d, ack = _login(g, "admin", "adminpw")
    assert d["user"]["role"] == "owner"
    st, _, r = _req(g + "/api/web/roster", cookie=ack)
    assert st == 200 and r["alumniAccount"] == "ccuqel_alumnus"
    people = [dict(p, status="alumni") if p["id"] == "member-alice" else p for p in r["people"]]
    st, _, out = _req(g + "/api/web/roster", "PUT", {"revision": r["revision"], "people": people}, ack)
    assert st == 200 and out["revision"] == r["revision"] + 1
    assert _req(g + "/api/web/audit", cookie=ack)[2]["entries"][0]["action"] == "graduate"
    st, d, _ = _login(g, "alice", "alicepw")
    assert st == 403 and d["reason"] == "not-allowed" and "校友" in d["error"]
    assert _req(g + "/api/web/me", cookie=ck)[0] == 401                    # 已登入的也失效
    # 校友共用帳號：改校友卡片（含剛畢業的 Alice）
    st, d, uck = _login(g, "ccuqel_alumnus", "alumpw")
    assert st == 200 and d["user"]["role"] == "alumni"
    st, _, v = _req(g + "/api/web/alumni", cookie=uck)
    assert st == 200 and set(v["ids"]) == {"member-校友甲", "member-alice"}
    st, _, ph = _req(g + "/api/web/alumni/member-alice/photo", "POST", cookie=uck, raw=PNG, ctype="image/png")
    assert st == 200
    f = {"photo": ph["url"], "tag": "新校友", "graduatedYear": "", "now": "", "links": []}
    st, _, e = _req(g + "/api/web/alumni/member-alice", "PUT", {"fields": f, "version": 0}, uck)
    assert st == 200 and e["pending"] and "member-alice" not in _req(g + "/api/web/people")[2]["alumni"]
    assert _req(g + "/api/web/alumni/member-alice/approve", "POST", {}, uck)[0] == 403
    st, _, e = _req(g + "/api/web/alumni/member-alice/approve", "POST", {}, ack)
    assert st == 200 and e["entry"]["version"] == 1
    assert _req(g + "/api/web/people")[2]["alumni"]["member-alice"]["tag"] == "新校友"
    assert _req(g + "/api/web/profile", "PUT", {"revision": 0, "data": _draft()}, uck)[0] == 403
    assert _req(g + "/api/web/roster", cookie=uck)[0] == 403
    assert _req(g + "/api/web/alumni/member-alice/restore", "POST", {"at": "x"}, uck)[0] == 403
    assert _req(g + "/api/web/media/../../x.png")[0] == 404


def test_nas_storage_status_and_plan(data, tmp_path):
    lib = tmp_path / "content" / "library" / "論文" / "碩士"
    lib.mkdir(parents=True)
    (lib / "2025_甲_題目.pdf").write_bytes(b"%PDF" + b"0" * 996)
    data.save_image("p-x", PNG)
    w_owner, w_member = data.who(ADMIN), data.who(ALICE)
    v = data.storage_view(fresh=True)
    assert v["volume"]["totalBytes"] > 0 and v["volume"]["usedBytes"] <= v["volume"]["totalBytes"]
    assert v["folders"]["thesis"] == {"paths": ["實驗室網站/library/論文", "實驗室網站/library/壁報"], "bytes": 1000,
                                      "files": 1}
    assert v["folders"]["avatar"]["files"] == 1 and v["locations"] is None
    plan = [{"id": "nas", "name": "實驗室 NAS", "provider": "nas", "quotaGB": 1, "active": True,
             "kinds": ["thesis", "knowledge", "journal", "avatar", "backup"]}]
    with pytest.raises(DataError):
        data.storage_put(ALICE, w_member, plan)
    for bad in ([], [dict(plan[0], provider="dropbox")], [dict(plan[0], kinds=["x"])], plan * 2,
                [dict(plan[0], quotaGB=0)]):
        with pytest.raises(DataError):
            data.storage_put(ADMIN, w_owner, bad)
    assert data.storage_put(ADMIN, w_owner, plan)["locations"] == plan


def test_hub_accounts_map_to_cards(data):
    hub = [{"username": "alice", "display_name": "Alice", "email": "a@example.org"},
           {"username": "u2", "display_name": "成員 甲"},                # 名字中間有空白也對得上
           {"username": "newbie", "display_name": "新同學"},             # 沒有卡片
           {"username": "gone", "display_name": "成員乙", "disabled": True},
           {"username": "ccuqel_alumnus", "display_name": "校友"}]
    v = data.accounts_view(hub)
    assert v["live"] and v["suggestions"] == {"member-alice": "alice", "member-甲": "u2"}
    names = {a["username"]: a for a in v["accounts"]}
    assert "ccuqel_alumnus" not in names and names["newbie"]["card"] is None and "suggest" not in names["gone"]
    assert "a@example.org" not in (data.root / "accounts.json").read_text()       # 不存信箱
    # 工作人員看到的是站長存下來的那份
    again = data.accounts_view(None)
    assert not again["live"] and again["fetchedAt"] and len(again["accounts"]) == 4
    # 對上之後就不再建議
    r = data.roster()
    people = [dict(p, account="alice") if p["id"] == "member-alice" else p for p in r["people"]]
    data.roster_put(ADMIN, data.who(ADMIN), r["revision"], people)
    v = data.accounts_view(None)
    assert v["suggestions"] == {"member-甲": "u2"}
    assert {a["username"]: a["card"] for a in v["accounts"]}["alice"] == "member-alice"


def test_http_owner_reads_hub_accounts(site):
    g = site
    _, _, ck = _login(g, "alice", "alicepw")
    assert _req(g + "/api/web/accounts", cookie=ck)[0] == 403
    _, _, ack = _login(g, "admin", "adminpw")
    st, _, d = _req(g + "/api/web/accounts", cookie=ack)
    assert st == 200 and d["live"] and {"admin", "alice"} <= {a["username"] for a in d["accounts"]}
    assert all("email" not in a for a in d["accounts"])


def test_first_save_uses_existing_card_and_duplicates_merge(data):
    # Hub 的顯示名稱跟卡片不一樣，但第一次儲存填的名字一樣 → 綁原本的卡片，不另建
    u = {"username": "QEL_TEST1", "display_name": "testname", "owner": False}
    w = data.who(u)
    assert w["card"] is None
    out = data.profile_put(u, w, 0, _draft(name="成員 乙", stage="undergraduate"))
    assert out["card"] == "member-乙" and len(data.roster()["people"]) == 3
    # 之前已經多建了一張的（舊版行為）→ 列成可能重複，工作人員可以合併
    r = data.roster()
    r["people"].append({"id": "m-0123456789", "name": "成員甲", "account": "dup", "email": "", "role": "member",
                        "status": "active", "announcementEmail": True})
    r["revision"] += 1
    data._write("roster.json", r)
    dup = {"username": "dup", "display_name": "x", "owner": False}
    wd = data.who(dup)
    assert wd["card"] == "m-0123456789"
    data.profile_put(dup, wd, 0, _draft(name="成員甲", bio="我的簡介"))
    assert data.duplicates() == [{"from": "m-0123456789", "into": "member-甲", "name": "成員甲", "account": "dup"}]
    staff_w = {"role": "staff", "status": "active"}
    with pytest.raises(DataError):
        data.merge(dup, wd, "m-0123456789", "member-甲")               # 不是工作人員
    with pytest.raises(DataError):
        data.merge(ADMIN, staff_w, "member-甲", "m-0123456789")       # NAS 名單上的卡片不能被併掉
    data.merge(ADMIN, {"role": "owner", "status": "active"}, "m-0123456789", "member-甲")
    ids = [p["id"] for p in data.roster()["people"]]
    assert "m-0123456789" not in ids and data.who(dup)["card"] == "member-甲"
    assert data._read("profiles/member-甲.json", None)["data"]["bio"] == "我的簡介"
    assert data.duplicates() == [] and "m-0123456789" not in data.public()["profiles"]
    assert data.audit_tail()[0]["action"] == "merge"
