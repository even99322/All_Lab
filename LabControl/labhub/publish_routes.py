"""1.0.50：發佈程式（指定帳號上傳程式，發佈新程式 / 新版不用更新 Hub）。

    GET    /publish                                  → 發佈程式頁（站長與發佈者）
    GET    /api/platform/publish                     → 我能發佈的程式（各版本）、我的暫存檔
    POST   /api/platform/publish/stage?filename=&version=&size=   → 上傳到暫存（辨識程式與版本；沒權限就拒絕）
    POST   /api/platform/publish/items/<id>  {notes} → 發佈
    DELETE /api/platform/publish/items/<id>          → 刪掉暫存
    POST   /api/platform/programs  {id, name, app, description, note, prefixes, github, hidden}  → 登記新程式
    PUT    /api/platform/programs/<id>               → 修改登記
    DELETE /api/platform/programs/<id>               → 刪除登記（站長；要先下架所有版本）
    GET    /api/platform/publishers                  → 發佈者清單（站長）
    PUT    /api/platform/publishers/<帳號> {programs: [..] | "*", can_register}  （站長）
    DELETE /api/platform/publishers/<帳號>            （站長）
    DELETE /api/platform/modules/<id>/<版本>          → 下架某一版（站長）

權限：站長全部；發佈者只能上傳 / 發佈被指定的程式（或自己登記的），只看得到自己上傳的暫存檔；
Hub 與論文庫只有站長能在控制台更新。程式登記是資料（檔名前綴、GitHub 標籤前綴），Hub 不用改程式碼。
公開規範：docs/PUBLISHING.md。只用標準函式庫。
"""
from __future__ import annotations

from typing import Any, Dict

from .server import Handler, HubHTTPError, route

P = r"/api/platform"


def _plat(h: Handler):
    return h.hub.platform


def _me(h: Handler) -> Dict[str, Any]:
    u = h.user()
    if not _plat(h).is_publisher(u):
        raise HubHTTPError(403, "你還不是發佈者：請站長在「發佈程式」頁把你的帳號加進發佈者")
    return u


def _by(h: Handler) -> str:
    return h.user().get("username", "") or h.ip


def _program_view(plat, mid: str, m: Dict[str, Any], u: Dict[str, Any]) -> Dict[str, Any]:
    from .platform import BUILTIN_PROGRAMS

    return {"id": mid, "name": m.get("name", mid), "app": m.get("app", ""), "description": m.get("description", ""),
            "note": m.get("note", ""), "prefixes": m.get("prefixes") or [], "github": m.get("github", ""),
            "hidden": bool(m.get("hidden")), "builtin": mid in BUILTIN_PROGRAMS, "registered": bool(m.get("program")),
            "by": m.get("by", ""), "latest": m.get("latest"), "can_publish": plat.can_publish(u, mid),
            "versions": [{"version": v["version"], "notes": v.get("notes", ""), "time": v.get("time"),
                          "by": v.get("by"), "files": [{k: f.get(k) for k in ("name", "size", "platform", "arch")}
                                                       for f in v["files"]]}
                         for v in (m.get("versions") or [])[:8]]}


@route("GET", r"/publish", auth="user")
def _publish_page(h: Handler) -> None:
    from .web_nav import page

    page(h, "publish.html", "publish")


@route("GET", r"/publish/spec\.md", auth="user")
def _publish_spec(h: Handler) -> None:
    """公開規範（static/publishing.md；repo 裡 LabControl/docs/PUBLISHING.md 指到它）。"""
    from .server import STATIC

    body = (STATIC / "publishing.md").read_bytes()
    h.send_response(200)
    h.send_header("Content-Type", "text/markdown; charset=utf-8")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-cache")
    h.end_headers()
    h.wfile.write(body)


@route("GET", P + r"/publish", auth="user")
def _publish_info(h: Handler) -> None:
    u = h.user()
    plat = _plat(h)
    pub = plat.publisher(str(u.get("username") or ""))
    me = {"username": u.get("username"), "owner": bool(u.get("owner")), "publisher": plat.is_publisher(u),
          "programs": ["*"] if u.get("owner") else (pub or {}).get("programs", []),
          "can_register": plat.can_register(u)}
    if not me["publisher"]:
        h._json({"ok": True, "me": me, "programs": [], "items": []})
        return
    progs = [_program_view(plat, mid, m, u) for mid, m in plat.programs().items()]
    if not u.get("owner"):
        progs = [p for p in progs if p["can_publish"]]
    items = [it for it in h.hub.console.items_by(_by(h)) if it.get("kind") != "web"]
    h._json({"ok": True, "me": me, "programs": progs, "items": items})


@route("POST", P + r"/publish/stage", auth="user")
def _publish_stage(h: Handler) -> None:
    u = _me(h)
    data = h._body_bytes(h.hub.cfg.max_upload)
    q = h._query()
    want = q.get("size", "")
    if want.isdigit() and int(want) != len(data):
        raise HubHTTPError(400, f"上傳不完整（收到 {len(data):,} / {int(want):,} bytes），請重新上傳")
    con = h.hub.console
    it = con.stage(q.get("filename", ""), data, _by(h), q.get("version", ""), user=u)
    if it.get("kind") == "web":                     # 站長也一樣：Hub、論文庫到控制台更新
        con.discard(it["id"])
        raise HubHTTPError(400, f"{it.get('name')} 請到「控制台」更新，這一頁只發佈程式")
    h._json(dict(it, ok=True))


@route("POST", P + r"/publish/items/([0-9a-f]+)", auth="user")
def _publish_item(h: Handler, sid: str) -> None:
    u = _me(h)
    b = h._json_body() if int(h.headers.get("Content-Length") or 0) else {}
    notes = b.get("notes") if isinstance(b, dict) else None
    con = h.hub.console
    it = con.get(sid)
    if it.get("by") != _by(h) and not u.get("owner"):
        raise HubHTTPError(404, "沒有這個上傳的檔案")
    if it.get("kind") == "web":
        raise HubHTTPError(400, "Hub、論文庫請到「控制台」更新")
    res = con.publish(sid, _by(h), notes, user=u)
    _plat(h).audit(_by(h), "publish", f"{res.get('target')} {res.get('version')} {res.get('file')}")
    h._json(dict(res, ok=True))


@route("DELETE", P + r"/publish/items/([0-9a-f]+)", auth="user")
def _publish_discard(h: Handler, sid: str) -> None:
    u = _me(h)
    con = h.hub.console
    it = con.get(sid)
    if it.get("by") != _by(h) and not u.get("owner"):
        raise HubHTTPError(404, "沒有這個上傳的檔案")
    con.discard(sid)
    h._json({"ok": True})


# ---- 程式登記 --------------------------------------------------------------------------
@route("POST", P + r"/programs", auth="user")
def _program_add(h: Handler) -> None:
    u = _me(h)
    if not _plat(h).can_register(u):
        raise HubHTTPError(403, "你沒有「新增程式」的權限：請站長登記，或開放你新增程式")
    b = h._json_body()
    if not isinstance(b, dict):
        raise HubHTTPError(400, "需要 JSON 物件")
    m = _plat(h).register_program(str(b.get("id") or ""), b, _by(h))
    h._json({"ok": True, "program": _program_view(_plat(h), m["id"], m, u)})


@route("PUT", P + r"/programs/([a-z0-9_-]+)", auth="user")
def _program_edit(h: Handler, mid: str) -> None:
    u = _me(h)
    plat = _plat(h)
    if not u.get("owner") and not (plat.can_register(u) and plat.can_publish(u, mid)):
        raise HubHTTPError(403, "只有站長，或能新增程式且能發佈這個程式的人可以修改登記")
    b = h._json_body()
    if not isinstance(b, dict):
        raise HubHTTPError(400, "需要 JSON 物件")
    m = plat.update_program(mid, b, _by(h))
    h._json({"ok": True, "program": _program_view(plat, mid, m, u)})


@route("DELETE", P + r"/programs/([a-z0-9_-]+)", auth="owner")
def _program_delete(h: Handler, mid: str) -> None:
    _plat(h).delete_program(mid, _by(h))
    h._json({"ok": True})


@route("DELETE", P + r"/modules/([a-z0-9_-]+)/([0-9.]+)", auth="owner")
def _unrelease(h: Handler, mid: str, version: str) -> None:
    from .packages import OWNER_ONLY_TARGETS

    if mid in OWNER_ONLY_TARGETS:
        raise HubHTTPError(400, "Hub、論文庫、平台監控不能在這裡下架")
    res = _plat(h).remove_release(mid, version, _by(h))
    try:
        h.hub.console._cur_at = 0
    except Exception:  # noqa: BLE001
        pass
    h._json(dict(res, ok=True))


# ---- 發佈者（站長） -----------------------------------------------------------------------
@route("GET", P + r"/publishers", auth="owner")
def _publishers(h: Handler) -> None:
    plat = _plat(h)
    users = []
    try:
        users = [{"username": x.get("username"), "display_name": x.get("display_name") or "",
                  "disabled": bool(x.get("disabled")), "owner": bool(x.get("owner"))}
                 for x in plat.users(h.session()) if x.get("username")]
    except Exception:  # noqa: BLE001 — 論文庫暫時連不到：照樣列出發佈者，帳號手動輸入
        users = []
    h._json({"ok": True, "publishers": plat.publishers(), "users": users,
             "programs": [{"id": k, "name": v.get("name", k)} for k, v in plat.programs().items()]})


@route("PUT", P + r"/publishers/([^/]+)", auth="owner")
def _publisher_set(h: Handler, username: str) -> None:
    b = h._json_body()
    if not isinstance(b, dict):
        raise HubHTTPError(400, "需要 JSON 物件")
    p = _plat(h).set_publisher(_by(h), username, b.get("programs", []), bool(b.get("can_register")))
    h._json({"ok": True, "publisher": p})


@route("DELETE", P + r"/publishers/([^/]+)", auth="owner")
def _publisher_del(h: Handler, username: str) -> None:
    _plat(h).remove_publisher(_by(h), username)
    h._json({"ok": True})
