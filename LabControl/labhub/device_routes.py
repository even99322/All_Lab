"""1.0.82：控制台「裝置」（站長）與桌面版登入後核准回報憑證。邏輯在 devices.py。"""
from __future__ import annotations

from typing import Any, Dict, List

from .devices import KEY_HEADER, DeviceError
from .platform_routes import C, P, _by, _plat
from .server import Handler, HubHTTPError, route

NEED_KEY = "這台電腦的回報還沒核准：請更新並登入平台桌面版，或請站長在控制台「裝置」核准"


def check_report(h: Handler, b: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """回報（流量、HFSS）進來時呼叫：記下是哪台、有沒有核准；站長設成只收核准的 → 403。"""
    st = h.hub.creds
    if h.hub.cfg.token is None:                                    # 整個 Hub 關掉權限檢查（測試、封閉網路）
        return {"state": "ok", "collector": True}
    r = st.report(h.headers.get(KEY_HEADER, ""), kind, h.ip, host=b.get("host"), user=b.get("user"),
                  version=b.get("version"), nm_id=b.get("id") if kind == "net" else "")
    if st.strict and r["state"] != "ok" or r["state"] == "blocked":
        raise HubHTTPError(403, NEED_KEY)
    return r


def _call(fn: Any, *a: Any, **kw: Any) -> Any:
    try:
        return fn(*a, **kw)
    except DeviceError as e:
        raise HubHTTPError(400, str(e)) from None


def _body(h: Handler) -> Dict[str, Any]:
    b = h._json_body()
    return b if isinstance(b, dict) else {}


@route("POST", P + r"/device-key", auth="user")
def _enroll(h: Handler) -> None:
    b, u = _body(h), h.user()
    r = _call(h.hub.creds.enroll, b.get("key"), u.get("username", ""), bool(u.get("owner")), str(b.get("host") or ""))
    h._json(dict(r, ok=True))


def _collectors(h: Handler) -> List[Dict[str, Any]]:
    """另一間實驗室的代讀電腦，以及它有沒有核准。"""
    try:
        from . import netsites, netusage

        st = netusage.store(h.hub)
        out = []
        reps = h.hub.creds.view()["reporters"]
        for sid, c in netsites.sites(st).items():
            did = c.get("collector")
            if not did:
                continue
            base = {"site": sid, "name": c.get("name") or sid, "reporter": "", "ip": ""}
            mine = [r for r in reps if r.get("nm_id") == did and r["state"] != "blocked"]
            good = [r for r in mine if r["state"] == "ok" and r["collector"]]
            if not mine:
                out.append(dict(base, host=(st.pcs.get(did) or {}).get("host") or did, state="old"))
            for r in good or mine:                      # 還沒核准、又有好幾台自稱是它 → 全部列出來讓站長認（看位址）
                out.append(dict(base, host=r["host"] or did, ip=r["ip"], reporter=r["id"], state="ok" if good else "pending"))
        return out
    except Exception:  # noqa: BLE001 - 網路用量讀不到時，其他裝置照樣能管理
        return []


@route("GET", C + r"/devices", auth="owner")
def _view(h: Handler) -> None:
    from . import webui

    h._json(dict(h.hub.creds.view(), ok=True, auth=h.hub.cfg.token is not None, collectors=_collectors(h),
                 agent=h.hub.console.agent.mode, webui=webui.mode(h.hub)))


@route("POST", C + r"/(?:devices|measure-pc)", auth="owner")
def _issue(h: Handler) -> None:
    """建立（同名 = 換新）一台量測電腦的 token。只有這一次看得到。"""
    if h.hub.cfg.token is None:
        raise HubHTTPError(400, "這個 Hub 沒有開啟權限檢查，不需要 token")
    info, tok = _call(h.hub.creds.issue, _body(h).get("name"), _by(h))
    _plat(h).audit(_by(h), "device-token", f"{info['name']} @ {h.ip}")
    h._json({"ok": True, "id": info["id"], "name": info["name"], "token": tok})


@route("PATCH", C + r"/devices/([0-9a-f]{10})", auth="owner")
def _patch(h: Handler, did: str) -> None:
    off = bool(_body(h).get("disabled"))
    name = _call(h.hub.creds.set_disabled, did, off)
    _plat(h).audit(_by(h), "device-disable" if off else "device-enable", name)
    h._json({"ok": True})


@route("DELETE", C + r"/devices/([0-9a-f]{10})", auth="owner")
def _delete(h: Handler, did: str) -> None:
    name = _call(h.hub.creds.remove, did)
    _plat(h).audit(_by(h), "device-remove", name)
    h._json({"ok": True})


@route("PUT", C + r"/devices/shared", auth="owner")
def _shared(h: Handler) -> None:
    b = _body(h)
    _call(h.hub.creds.set_shared, bool(b.get("enabled")), bool(b.get("force")))
    _plat(h).audit(_by(h), "shared-token", "開啟" if b.get("enabled") else "停用")
    h._json({"ok": True})


@route("PUT", C + r"/reporters/strict", auth="owner")
def _strict(h: Handler) -> None:
    b = _body(h)
    _call(h.hub.creds.set_strict, bool(b.get("enabled")), bool(b.get("force")))
    _plat(h).audit(_by(h), "report-strict", "只收核准的回報" if b.get("enabled") else "接受沒有憑證的回報")
    h._json({"ok": True})


@route("POST", C + r"/reporters/approve", auth="owner")
def _approve_all(h: Handler) -> None:
    n = h.hub.creds.approve_all(_by(h))
    _plat(h).audit(_by(h), "report-approve", f"{n} 台")
    h._json({"ok": True, "approved": n})


@route("PUT", C + r"/reporters/([0-9a-f]{10})", auth="owner")
def _reporter(h: Handler, rid: str) -> None:
    b = _body(h)
    col = b.get("collector")
    r = _call(h.hub.creds.set_reporter, rid, b.get("state"), None if col is None else bool(col), _by(h))
    _plat(h).audit(_by(h), "report-device", f"{r['host']}：{r['state']}{'、可代讀路由器' if r['collector'] else ''}")
    h._json({"ok": True})


@route("PUT", C + r"/webui", auth="owner")
def _webui(h: Handler) -> None:
    from . import webui

    m = str(_body(h).get("mode") or "")
    if m not in webui.MODES:
        raise HubHTTPError(400, "模式不對")
    webui.set_mode(h.hub, m)
    _plat(h).audit(_by(h), "webui", webui.MODES[m])
    h._json({"ok": True, "mode": m})
