"""1.0.46：設備登記——沒有備註的手機 / 電腦連上實驗室網路後要登記身分，寬限期過了還沒登記就由路由器封鎖上網。

資料（netusage.json 的 extra）：
    reg       {MAC: {name, role（student / teacher / guest）, until（訪客到期日 YYYY-MM-DD）, by, t, site}}
    enforce   {site: {on, since, grace（分鐘）}}         site = "main"（本實驗室）或其他實驗室代號
    regblock  {MAC: {site, t, why（unregistered / expired）}}  這裡封鎖的（解除時只解除這些）
    expired   {MAC: t}                                   訪客到期 → 立刻封鎖，重新登記才解除

「已登記」= 有登記、或在網路用量改過名稱（有備註）、或裝了流量監看、或是 NAS。

1.0.58：強制監控（enforce.monitor）——電腦一定要有量子工程平台桌面版（或流量監看）在背景回報：
    登記、備註都不算；最後一次回報（或開啟強制監控、或第一次出現）後 grace 分鐘還沒有回報就停網。
    站長可以「放行一天」（mpass {MAC: 到期時間}），接上監控就自動解除。手機、平板照舊用登記。
只管手機 / 平板與電腦（路由器回報的裝置類型、名稱、隨機 MAC 判斷）；其他（儀器、印表機…）和認不出的不封鎖。
開啟強制登記那一刻已經在網路上出現過的設備不受影響（不會把正在量測的電腦擋掉），之後新出現的才要登記。

封鎖：本實驗室 = Netgear 存取控制（Hub 讀路由器時順便做）；其他實驗室 = 代讀電腦用華碩家長電腦控制
（只擋上網，內網照通 → 被擋的手機還開得了代讀電腦上的登記頁）。
登記頁：本實驗室 http://<NAS>:8765/reg（不用登入，只認實驗室網段，只能登記自己這台）；
       其他實驗室：代讀電腦上的流量監看開 http://<代讀電腦>:47680/（回報時轉給 Hub）。
"""
from __future__ import annotations

import datetime as _dt
import ipaddress
import re
import threading
import time
from typing import Any, Dict, Iterable, List, Optional

from .server import Handler, HubHTTPError, route

ROLES = {"student": "學生", "teacher": "老師", "guest": "訪客"}
REG_PORT = 47680
GRACE_DEFAULT = 15
BLOCK_TRIES = 3                 # 1.0.64：送出停網後路由器還是「允許」→ 再送，3 次後標成「路由器沒有照做」
BLOCK_RETRY_S = 1800            # 之後每 30 分鐘再試一次
# 華碩 clientlist 的 type（www/client_function.js）
ASUS_PHONE = {"33", "10", "28", "19", "9", "73", "21", "29", "20", "31", "32"}
ASUS_PC = {"34", "14", "1", "72", "37", "35", "6", "38", "15", "30"}
ASUS_OTHER = {"2", "24", "4", "39", "40", "18", "41", "25", "26", "43", "44", "45"}
PHONE_WORDS = ("iphone", "ipad", "android", "galaxy", "smartphone", "phone", "pixel", "redmi", "xiaomi", "oppo",
               "vivo", "huawei", "samsung", "mobile", "tablet", "realme", "oneplus", "sony xperia", "zenfone")
PC_WORDS = ("desktop", "laptop", "notebook", "macbook", "imac", "mac mini", "computer", "windows", "thinkpad",
            "surface", "ultrabook", "workstation")
OTHER_WORDS = ("printer", "camera", "router", "repeater", "extender", "nas", "server", "switch", "tv", "chromecast",
               "speaker", "homepod", "alexa", "echo", "kindle", "scanner", "console", "playstation", "xbox", "nintendo")


def _s(v: Any, n: int = 80) -> str:
    return re.sub(r"[\x00-\x1f<>]", "", str(v or "")).strip()[:n]


def norm_mac(m: Any) -> str:
    parts = re.split(r"[:\-]", str(m or "").strip())
    if len(parts) != 6:
        return ""
    try:
        return ":".join(f"{int(p, 16):02X}" for p in parts)
    except ValueError:
        return ""


def random_mac(mac: str) -> bool:
    """手機的「私人 Wi-Fi 位址」：第一個位元組的 locally administered 位元。"""
    try:
        return bool(int(mac.split(":")[0], 16) & 0x02)
    except (ValueError, IndexError):
        return False


def classify(d: Dict[str, Any]) -> str:
    """phone / computer / other / unknown（unknown 不封鎖）。"""
    t = str(d.get("dtype") or "").strip()
    if t in ASUS_PHONE:
        return "phone"
    if t in ASUS_PC:
        return "computer"
    if t in ASUS_OTHER:
        return "other"
    text = " ".join(str(d.get(k) or "") for k in ("dtype", "model", "vendor", "router_name", "name")).lower()
    if any(w in text for w in OTHER_WORDS):
        return "other"
    if any(w in text for w in PHONE_WORDS):
        return "phone"
    if any(w in text for w in PC_WORDS) or re.search(r"\b(desktop|laptop)-[a-z0-9]+", text):
        return "computer"
    mac = str(d.get("mac") or "")
    wireless = bool(re.search(r"ghz|wifi|wi-fi|wireless|5g|2\.4g|6g", str(d.get("conn") or d.get("type") or "").lower()))
    if mac and random_mac(mac) and (wireless or not d.get("conn")):
        return "phone"
    return "unknown"


KIND_TEXT = {"phone": "手機 / 平板", "computer": "電腦", "other": "其他設備", "unknown": "認不出類型"}


# ---------------------------------------------------------------- 資料
def _x(st: Any) -> Dict[str, Any]:
    e = st.extra
    for k in ("reg", "enforce", "regblock", "expired", "mpass", "allow", "protect"):
        if not isinstance(e.get(k), dict):
            e[k] = {}
    return e


MONITOR_FRESH = 15 * 60          # 1.0.58：監控最後一次回報在這段時間內 = 有監控


def enforce_cfg(st: Any, site: str) -> Dict[str, Any]:
    c = _x(st)["enforce"].get(site) or {}
    return {"on": bool(c.get("on")), "since": float(c.get("since") or 0), "grace": int(c.get("grace") or GRACE_DEFAULT),
            "monitor": bool(c.get("monitor")), "msince": float(c.get("msince") or 0)}


def pass_until(st: Any, mac: str, now: Optional[float] = None) -> float:
    """1.0.58：站長放行到什麼時候（0 = 沒放行 / 過期）。"""
    now = st.now() if now is None else now
    t = float(_x(st)["mpass"].get(norm_mac(mac)) or 0)
    return t if t > now else 0.0


# ---------------------------------------------------------------- 1.0.62：永遠不擋的設備
#: NAS（Hub、論文庫、資料都在上面）與路由器：不管設定怎樣都不會被停網。NAS 的 MAC 第一次看到就記下來，IP 換了也認得
DEFAULT_PROTECT = ("192.168.50.2",)


def protected_ips(st: Any, site: str = "main") -> List[str]:
    ips = list(DEFAULT_PROTECT) if site == "main" else []
    if site == "main":
        ips += [str(st.cfg.get("nas", {}).get("host") or ""), str(st.cfg.get("router", {}).get("host") or "")]
    else:
        try:
            from .netsites import sites

            ips.append(str((sites(st).get(site) or {}).get("host") or ""))
        except Exception:  # noqa: BLE001
            pass
    return [i for i in dict.fromkeys(ips) if i]


def register_protected_mac(st: Any, mac: str) -> None:
    mac = norm_mac(mac)
    if mac and mac not in _x(st)["protect"]:
        with st.lock:
            _x(st)["protect"][mac] = st.now()
            st._dirty = True


def is_protected(st: Any, site: str, d: Dict[str, Any]) -> bool:
    mac = norm_mac(d.get("mac"))
    if mac and mac in _x(st)["protect"]:
        return True
    ips = [x for x in re.split(r"[,\s]+", str(d.get("ip") or "")) if x]
    hit = d.get("kind") == "nas" or any(ip in protected_ips(st, site) for ip in ips)
    if hit and mac and site == "main" and (d.get("kind") == "nas" or str(st.cfg.get("nas", {}).get("host") or "192.168.50.2") in ips):
        register_protected_mac(st, mac)
    return hit


def check_block_allowed(st: Any, mac: str, ip: str = "", site: str = "main") -> None:
    """手動封鎖前：NAS、路由器不行。"""
    if is_protected(st, site, {"mac": mac, "ip": ip}):
        raise HubHTTPError(400, "NAS 與路由器不能封鎖（Hub、論文庫、資料都在 NAS 上）")


# ---------------------------------------------------------------- 1.0.59：白名單 IP（每間實驗室各自一份）
MAX_ALLOW = 200


def _allow_entry(line: str) -> Optional[tuple]:
    """一行 → (起, 迄) 整數位址；可以是 192.168.50.20、192.168.50.0/28、192.168.50.200-192.168.50.220
    （後面 # 開始是備註）。格式不對丟 ValueError。"""
    t = line.split("#", 1)[0].strip()
    if not t:
        return None
    if "-" in t:
        a, b = (ipaddress.ip_address(x.strip()) for x in t.split("-", 1))
        if a.version != b.version or int(b) < int(a):
            raise ValueError(t)
        return int(a), int(b), a.version
    n = ipaddress.ip_network(t, strict=False)
    return int(n.network_address), int(n.broadcast_address), n.version


def allow_lines(st: Any, site: str) -> List[str]:
    v = _x(st)["allow"].get(site)
    return [str(x) for x in v] if isinstance(v, list) else []


def set_allow(st: Any, site: str, text: Any) -> List[str]:
    lines = [ln.strip() for ln in (text if isinstance(text, list) else str(text or "").splitlines())]
    lines = [ln[:120] for ln in lines if ln.split("#", 1)[0].strip()]
    if len(lines) > MAX_ALLOW:
        raise HubHTTPError(400, f"白名單最多 {MAX_ALLOW} 行")
    for ln in lines:
        try:
            _allow_entry(ln)
        except ValueError:
            raise HubHTTPError(400, f"看不懂這一行：{ln}（填 IP、192.168.50.0/28 或 起-迄）") from None
    with st.lock:
        if lines:
            _x(st)["allow"][site] = lines
        else:
            _x(st)["allow"].pop(site, None)
        st._dirty = True
    st.save()
    return lines


def allowed_ip(st: Any, site: str, ip: Any) -> str:
    """這個（或這些，逗號分開）IP 在白名單裡 → 對到的那一行；不在 → ""。"""
    lines = allow_lines(st, site)
    if not lines or not ip:
        return ""
    addrs = []
    for x in re.split(r"[,\s]+", str(ip)):
        try:
            a = ipaddress.ip_address(x.split("%", 1)[0])
            addrs.append((int(a), a.version))
        except ValueError:
            continue
    for ln in lines:
        try:
            e = _allow_entry(ln)
        except ValueError:
            continue
        if e and any(v == e[2] and e[0] <= n <= e[1] for n, v in addrs):
            return ln
    return ""


FOREVER = 4102444800.0          # 2100-01-01：「免監控」（量測儀器本身的電腦等裝不了桌面版的）


def grant_pass(st: Any, mac: str, hours: float = 24.0) -> float:
    """放行 hours 小時（0 = 取消；-1 = 永久免監控）。"""
    mac = norm_mac(mac)
    if not mac:
        raise HubHTTPError(400, "MAC 格式不對")
    forever = float(hours) < 0
    hours = max(0.0, min(float(hours or 0), 24 * 7))
    x = _x(st)
    with st.lock:
        if forever:
            x["mpass"][mac] = FOREVER
        elif hours <= 0:
            x["mpass"].pop(mac, None)
        else:
            x["mpass"][mac] = st.now() + hours * 3600
        for m in [m for m, t in x["mpass"].items() if float(t or 0) < st.now()]:
            x["mpass"].pop(m, None)
        st._dirty = True
    st.save()
    return float(x["mpass"].get(mac) or 0)


def _monitor_state(st: Any, cfg: Dict[str, Any], d: Dict[str, Any], mac: str, now: float) -> Optional[Dict[str, Any]]:
    """強制監控開著、這台是電腦：回這台的監控狀態；不適用 → None。"""
    seen = float(d.get("watch_seen") or 0)
    if d.get("watched") and now - seen < MONITOR_FRESH:
        return {"state": "ok", "how": "watched"}
    pu = pass_until(st, mac, now)
    if pu:
        return {"state": "ok", "how": "pass", "until_t": pu, "forever": pu >= FOREVER}
    base = max(float(d.get("first") or now), cfg["msince"] or now, seen)
    left = base + cfg["grace"] * 60 - now
    return {"state": "pending" if left > 0 else "due", "left": max(0, int(left)), "why": "unmonitored"}


def _today(st: Any) -> str:
    try:
        return st.today()
    except Exception:  # noqa: BLE001
        return time.strftime("%Y-%m-%d")


def expire_guests(st: Any) -> List[str]:
    """訪客到期 → 拿掉登記、記成 expired（強制登記開著的實驗室會立刻封鎖）。"""
    x = _x(st)
    today = _today(st)
    gone = [m for m, r in x["reg"].items() if r.get("role") == "guest" and r.get("until") and r["until"] < today]
    for m in gone:
        x["reg"].pop(m, None)
        x["expired"][m] = st.now()
    if gone:
        st._dirty = True
    return gone


def registered(st: Any, mac: str) -> Optional[Dict[str, Any]]:
    mac = norm_mac(mac)
    if not mac:
        return None
    x = _x(st)
    r = x["reg"].get(mac)
    if r:
        return dict(r, how="reg")
    if mac in x["expired"]:
        return None
    if st.alias(f"mac:{mac}", ""):
        return {"how": "alias", "name": st.alias(f"mac:{mac}", "")}
    return None


def state_of(st: Any, site: str, d: Dict[str, Any], now: Optional[float] = None) -> Dict[str, Any]:
    """一台設備的登記狀態：ok / pending（剩 left 秒）/ blocked / exempt（不用登記）/ none（強制登記沒開、未登記）。"""
    now = st.now() if now is None else now
    mac = norm_mac(d.get("mac"))
    kind = d.get("dkind") or classify(d)
    out: Dict[str, Any] = {"kind": kind, "kind_text": KIND_TEXT.get(kind, "")}
    if is_protected(st, site, d):                       # 1.0.62：NAS、路由器永遠不擋
        out.update(state="ok", how="protected")
        return out
    wl = allowed_ip(st, site, d.get("ip"))
    if wl:                                              # 1.0.59：白名單 IP：不受強制登記與強制監控影響
        out.update(state="ok", how="allow", allow=wl)
        return out
    cfg0 = enforce_cfg(st, site)
    if cfg0["monitor"] and mac and kind == "computer" and d.get("kind") != "nas":
        out.update(_monitor_state(st, cfg0, d, mac, now))
        if out["state"] == "due":
            _block_progress(st, site, mac, d, out)
        return out
    if d.get("kind") in ("pc", "nas") or d.get("watched") is True or d.get("pc_known"):
        out["state"] = "ok"
        out["how"] = "watched"
        return out
    if not mac:
        out["state"] = "exempt"
        return out
    r = registered(st, mac)
    if r:
        out.update(state="ok", how=r.get("how"), role=r.get("role", ""), role_text=ROLES.get(r.get("role", ""), ""),
                   until=r.get("until", ""))
        return out
    x = _x(st)
    if mac in x["regblock"]:
        out["state"] = "due"
        out["why"] = x["regblock"][mac].get("why", "")
        _block_progress(st, site, mac, d, out)
        return out
    cfg = enforce_cfg(st, site)
    expired = mac in x["expired"]
    if kind not in ("phone", "computer") and not expired:
        out["state"] = "exempt" if cfg["on"] else "none"
        return out
    if not cfg["on"]:
        out["state"] = "none"
        return out
    first = float(d.get("first") or now)
    if not expired and first <= cfg["since"]:
        out["state"] = "none"            # 開啟強制登記前就在的：不封鎖，只標未登記
        out["old"] = True
        return out
    left = 0.0 if expired else first + cfg["grace"] * 60 - now
    out["state"] = "pending" if left > 0 else "due"
    out["left"] = max(0, int(left))
    if expired:
        out["why"] = "expired"
    return out


def _block_progress(st: Any, site: str, mac: str, d: Dict[str, Any], out: Dict[str, Any]) -> None:
    """1.0.64：該停網的設備 —— blocked（路由器確認擋了）/ due（還沒送、或送了路由器還沒回報）＋ failed（路由器沒照做）。
    1.0.66：還沒送成功、上一次停網出錯 → error（設備表直接顯示原因）。"""
    b = _x(st)["regblock"].get(mac)
    if not b:
        res = (getattr(st, "status", None) or {}).get(f"netreg_{site}") or {}
        if res.get("ok") is False and res.get("error"):
            out["error"] = str(res["error"])[:300]
        return
    if str(d.get("allow") or "") == "Block" or (b.get("confirmed") and d.get("allow") != "Allow"):
        out["state"] = "blocked"
    elif b.get("failed"):
        out["failed"] = True
        out["tries"] = int(b.get("tries") or 1)
    else:
        out["sent"] = True


def annotate(st: Any, site: str, devices: Iterable[Dict[str, Any]]) -> None:
    now = st.now()
    for d in devices:
        if d.get("mac") or d.get("kind") in ("pc", "nas"):
            d["reg"] = state_of(st, site, d, now)


def want_blocked(st: Any, site: str, devices: Iterable[Dict[str, Any]]) -> Dict[str, str]:
    """這間實驗室現在應該被擋的 MAC → 原因。強制登記、強制監控都沒開 → 空的（之前擋的都解除）。"""
    cfg = enforce_cfg(st, site)
    if not cfg["on"] and not cfg["monitor"]:
        return {}
    now = st.now()
    out: Dict[str, str] = {}
    x = _x(st)
    for d in devices:
        mac = norm_mac(d.get("mac"))
        if not mac:
            continue
        s = state_of(st, site, d, now)
        if s["state"] in ("due", "blocked"):
            out[mac] = s.get("why") or x["regblock"].get(mac, {}).get("why") or "unregistered"
    # 已經擋了、現在離線的：還沒登記就繼續擋著（1.0.58：沒監控的，放行或關掉強制監控才解除）
    seen_now = {norm_mac(d.get("mac")) for d in devices}
    for mac, b in x["regblock"].items():
        if b.get("site") != site or mac in out or mac in seen_now or allowed_ip(st, site, b.get("ip")) \
                or is_protected(st, site, {"mac": mac, "ip": b.get("ip")}):
            continue
        if b.get("why") == "unmonitored":
            if cfg["monitor"] and not pass_until(st, mac, now):
                out[mac] = "unmonitored"
        elif cfg["on"] and not registered(st, mac):
            out[mac] = b.get("why") or "unregistered"
    return out


def register(st: Any, mac: str, body: Dict[str, Any], by: str, site: str = "") -> Dict[str, Any]:
    mac = norm_mac(mac)
    if not mac:
        raise HubHTTPError(400, "MAC 格式不對")
    name = _s(body.get("name"), 40)
    role = str(body.get("role") or "")
    until = str(body.get("until") or "").strip()
    if not name:
        raise HubHTTPError(400, "請填設備名稱")
    if role not in ROLES:
        raise HubHTTPError(400, "請選身分（學生 / 老師 / 訪客）")
    if role == "guest":
        try:
            u = _dt.date.fromisoformat(until)
        except ValueError:
            raise HubHTTPError(400, "訪客請填到期日") from None
        if u.isoformat() < _today(st):
            raise HubHTTPError(400, "到期日已經過了")
        until = u.isoformat()
    else:
        until = ""
    x = _x(st)
    with st.lock:
        x["reg"][mac] = {"name": name, "role": role, "until": until, "by": _s(by, 60), "t": st.now(), "site": site}
        x["expired"].pop(mac, None)
        st.extra.setdefault("aliases", {})[f"mac:{mac}"] = name
        st._dirty = True
    st.save()
    return dict(x["reg"][mac], mac=mac)


def unregister(st: Any, mac: str) -> None:
    mac = norm_mac(mac)
    x = _x(st)
    with st.lock:
        x["reg"].pop(mac, None)
        st._dirty = True
    st.save()


def set_enforce(st: Any, site: str, on: bool, grace: int, monitor: Optional[bool] = None) -> Dict[str, Any]:
    x = _x(st)
    grace = max(1, min(int(grace or GRACE_DEFAULT), 24 * 60))
    with st.lock:
        old = x["enforce"].get(site) or {}
        since = float(old.get("since") or 0) if old.get("on") and on else (st.now() if on else 0)
        mon = bool(old.get("monitor")) if monitor is None else bool(monitor)
        msince = float(old.get("msince") or 0) if old.get("monitor") and mon else (st.now() if mon else 0)
        x["enforce"][site] = {"on": bool(on), "since": since, "grace": grace, "monitor": mon, "msince": msince}
        st._dirty = True
    st.save()
    return enforce_cfg(st, site)


# ---------------------------------------------------------------- 本實驗室：Netgear 存取控制
def enforce_main(st: Any, cl: Any, devices: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Hub 讀路由器時呼叫（背景執行緒）：把該擋的擋掉、登記了的解除。"""
    expire_guests(st)
    x = _x(st)
    ips = {norm_mac(d.get("mac")): str(d.get("ip") or "") for d in devices}
    router = {norm_mac(d.get("mac")): str(d.get("allow") or "") for d in devices}   # 路由器自己說的 Allow / Block
    want = want_blocked(st, "main", devices)
    have = {m for m, b in x["regblock"].items() if b.get("site") == "main"}
    now = st.now()
    # 1.0.64：擋了以後看路由器的「附加裝置」有沒有真的變成 Block；離線（連不上了）也算擋住
    redo = []
    with st.lock:
        for m in set(want) & have:
            b = x["regblock"][m]
            if router.get(m) == "Allow":
                b.pop("confirmed", None)
                tries = int(b.get("tries") or 1)
                b["failed"] = tries >= BLOCK_TRIES
                if tries < BLOCK_TRIES or now - float(b.get("t") or 0) > BLOCK_RETRY_S:
                    redo.append(m)
            elif not b.get("confirmed"):
                b["confirmed"] = now
                b.pop("failed", None)
                st._dirty = True
    confirmed = sorted(m for m in want if (x["regblock"].get(m) or {}).get("confirmed"))
    failed = sorted(m for m in want if (x["regblock"].get(m) or {}).get("failed"))
    res: Dict[str, Any] = {"time": now, "blocked": confirmed, "want": sorted(want), "failed": failed, "ok": True}
    if failed:
        res["warn"] = (f"路由器沒有照做：{len(failed)} 台已經送出停網 {BLOCK_TRIES} 次，路由器還是回報「允許」。"
                       "請到路由器管理頁「進階 → 安全性 → 存取控制」確認有打開、封鎖清單裡有沒有這幾台")
    if not (set(want) - have) and not (have - set(want)) and not redo:
        st.status["netreg_main"] = res
        return res
    try:
        if (set(want) - have or redo) and not cl.block_enabled():
            raise RuntimeError("路由器的「存取控制」沒有開：請在設備表封鎖一次任何設備（會詢問是否開啟），或到路由器管理頁打開")
        for m in sorted(set(want) - have):
            if is_protected(st, "main", {"mac": m, "ip": ips.get(m, "")}):      # 1.0.62：最後再確認一次
                continue
            cl.set_block(m, True)
            with st.lock:
                x["regblock"][m] = {"site": "main", "t": st.now(), "why": want[m], "ip": ips.get(m, ""), "tries": 1}
                st._dirty = True
            _audit(st, "netreg-block", m)
        for m in sorted(redo):
            cl.set_block(m, True)
            with st.lock:
                b = x["regblock"][m]
                b.update(t=st.now(), tries=int(b.get("tries") or 1) + 1)
                st._dirty = True
        for m in sorted(have - set(want)):
            cl.set_block(m, False)
            with st.lock:
                x["regblock"].pop(m, None)
                st._dirty = True
            _audit(st, "netreg-allow", m)
    except Exception as e:  # noqa: BLE001
        res.update(ok=False, error=str(e)[:300])
    st.status["netreg_main"] = res
    return res


def _audit(st: Any, what: str, mac: str) -> None:
    fn = getattr(st, "audit", None)
    if fn:
        try:
            fn("", what, mac)
        except Exception:  # noqa: BLE001
            pass


def main_devices(st: Any) -> List[Dict[str, Any]]:
    now = st.now()
    rd = st._rdev_view(now).get("devices") or []
    return [dict(r, conn=r.get("type", "")) for r in rd if r.get("online") and r.get("mac")]


def unblock_soon(st: Any, mac: str) -> None:
    """登記後馬上解除（不等下一次讀路由器）。"""
    x = _x(st)
    b = x["regblock"].get(norm_mac(mac))
    if not b or b.get("site") != "main":
        return

    def run() -> None:
        try:
            from .netusage import NetgearClient

            rc = st.cfg["router"]
            cl = NetgearClient(rc["host"], rc.get("user") or "admin", st._password(), int(rc.get("port") or 0))
            enforce_main(st, cl, main_devices(st))
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- 其他實驗室：代讀電腦
def site_devices(st: Any, sid: str) -> List[Dict[str, Any]]:
    from .netsites import sites

    c = sites(st).get(sid) or {}
    online = set(c.get("online") or [])
    watched_ips: Dict[str, float] = {}
    for pc in st.pcs.values():
        if pc.get("site") == sid:
            for ip in re.split(r"[,\s]+", str(pc.get("ip") or "")):
                if ip:
                    watched_ips[ip] = max(watched_ips.get(ip, 0.0), float(pc.get("seen") or 0))
    out = []
    for m, d in (c.get("devices") or {}).items():
        if m in online:
            out.append(dict(d, mac=m, conn=d.get("type", ""), watched=d.get("ip") in watched_ips,
                            watch_seen=watched_ips.get(d.get("ip") or "")))
    return out


def on_collector(st: Any, sid: str, b: Dict[str, Any]) -> Dict[str, Any]:
    """代讀電腦回報：收它的登記頁送來的登記、它套用封鎖的結果；回它該擋的 MAC 與登記頁要顯示的狀態。"""
    expire_guests(st)
    x = _x(st)
    acks = []
    devs = {norm_mac(d.get("mac")): d for d in site_devices(st, sid)}
    for r in (b.get("regs") or [])[:50]:
        if not isinstance(r, dict):
            continue
        rid = _s(r.get("id"), 40)
        mac = norm_mac(r.get("mac"))
        try:
            if mac not in devs and mac not in x["regblock"]:
                raise HubHTTPError(400, "那邊的路由器上沒有這台")
            register(st, mac, r, f"登記頁（{ _s(r.get('ip'), 40) }）", sid)
            acks.append({"id": rid, "ok": True})
        except HubHTTPError as e:
            acks.append({"id": rid, "ok": False, "error": str(e)})
    bs = b.get("block_state")
    if isinstance(bs, dict):
        applied = {norm_mac(m) for m in bs.get("macs") or []} - {""}
        with st.lock:
            for m in applied:
                if m not in x["regblock"] or x["regblock"][m].get("site") != sid:
                    x["regblock"][m] = {"site": sid, "t": st.now(), "why": "unregistered"}
            for m in [m for m, v in x["regblock"].items() if v.get("site") == sid and m not in applied]:
                x["regblock"].pop(m, None)
            st._dirty = True
        st.status[f"netreg_{sid}"] = {"time": st.now(), "ok": bool(bs.get("ok", True)),
                                      "error": _s(bs.get("error"), 300), "blocked": sorted(applied)}
    ds = b.get("dhcp_state")
    if isinstance(ds, dict):                                  # 1.0.47：手動指定 IP 的結果與路由器上全部的保留
        with st.lock:
            c = _site(st, sid)
            lst = [[norm_mac(r[0]), _s(r[1], 45)] for r in (ds.get("list") or [])[:200]
                   if isinstance(r, (list, tuple)) and len(r) >= 2 and norm_mac(r[0])]
            c["dhcp_state"] = {"ok": bool(ds.get("ok", True)), "error": _s(ds.get("error"), 300), "t": st.now(),
                               **({"list": lst} if ds.get("ok", True) else {"list": (c.get("dhcp_state") or {}).get("list", [])})}
            if ds.get("ok", True):
                have = {m for m, _ip in lst}
                rm = x.setdefault("dhcp_rm", {}).get(sid) or []
                x["dhcp_rm"][sid] = [m for m in rm if m in have]
            st._dirty = True
    want = want_blocked(st, sid, devs.values())
    page = {}
    now = st.now()
    for m, d in devs.items():
        s = state_of(st, sid, d, now)
        page[m] = {"state": s["state"], "left": s.get("left", 0), "kind": s["kind"],
                   "name": (registered(st, m) or {}).get("name", "")}
    dh = (x.get("dhcp") or {}).get(sid) or {}
    return {"site_block": sorted(want), "regs_ack": acks, "reg_status": page,
            "enforce": enforce_cfg(st, sid)["on"] or enforce_cfg(st, sid)["monitor"],
            "site_dhcp": {"set": {m: {"ip": v["ip"], "name": v.get("name", "")} for m, v in dh.items()},
                          "remove": list((x.get("dhcp_rm") or {}).get(sid) or [])}}


# ---------------------------------------------------------------- 1.0.47：手動指定 IP（華碩 DHCP 保留）
def _site(st: Any, sid: str) -> Dict[str, Any]:
    from .netsites import sites

    return sites(st)[sid]


def dhcp_view(st: Any, sid: str) -> Dict[str, Any]:
    """{MAC: {ip, managed}}：路由器上的保留（代讀電腦回報）＋ Hub 要設的（還沒套用的也算）。"""
    from .netsites import sites

    if sid not in sites(st):
        return {}
    out = {m: {"ip": ip, "managed": False} for m, ip in ((_site(st, sid).get("dhcp_state") or {}).get("list") or [])}
    for m in (_x(st).get("dhcp_rm") or {}).get(sid) or []:
        out.pop(m, None)
    for m, v in ((_x(st).get("dhcp") or {}).get(sid) or {}).items():
        out[m] = {"ip": v["ip"], "managed": True, "pending": out.get(m, {}).get("ip") != v["ip"]}
    return out


def dhcp_set(st: Any, sid: str, mac: str, ip: str, name: str, by: str) -> Dict[str, Any]:
    import ipaddress

    from .netsites import _nets, sites

    if sid == "main" or not sid:
        raise HubHTTPError(400, "本實驗室的 Netgear 沒有可以從外面設定的介面：請到路由器管理頁「進階 → 設定 → LAN 設定 → 位址保留」")
    if sid not in sites(st):
        raise HubHTTPError(404, "沒有這間實驗室")
    c = sites(st)[sid]
    if not c.get("collector"):
        raise HubHTTPError(409, "這間還沒有代讀電腦：要由代讀電腦設定路由器")
    mac = norm_mac(mac)
    if not mac:
        raise HubHTTPError(400, "MAC 格式不對")
    x = _x(st)
    with st.lock:
        man = x.setdefault("dhcp", {}).setdefault(sid, {})
        rm = x.setdefault("dhcp_rm", {}).setdefault(sid, [])
        ip = str(ip or "").strip()
        if not ip:
            if man.pop(mac, None) is not None or mac in dict((c.get("dhcp_state") or {}).get("list") or []):
                if mac not in rm:
                    rm.append(mac)
            st._dirty = True
            return {"ok": True, "mac": mac, "ip": ""}
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            raise HubHTTPError(400, "IP 格式不對") from None
        nets = [n for n in _nets(c.get("subnets") or []) if n.version == a.version]
        if not any(a in n for n in nets):
            raise HubHTTPError(400, f"{ip} 不在這間實驗室的網段（{'、'.join(c.get('subnets') or []) or '還沒設定網段'}）")
        if any(a == n.network_address or a == n.broadcast_address for n in nets):
            raise HubHTTPError(400, "不能用網段的第一個 / 最後一個位址")
        gw = ((st.pcs.get(c.get("collector") or "") or {}).get("gw") or {}).get("ip")
        for m, v in dhcp_view(st, sid).items():
            if m != mac and v["ip"] == ip:
                raise HubHTTPError(409, f"{ip} 已經指定給 {st.alias('mac:' + m, m)}")
        for m, d in (c.get("devices") or {}).items():
            if m != mac and d.get("ip") == ip and m in set(c.get("online") or []):
                raise HubHTTPError(409, f"{ip} 現在被 {st.alias('mac:' + m, d.get('name') or m)} 使用中：換一個，或等它離線")
        if gw and ip == gw:
            raise HubHTTPError(400, "這是路由器自己的位址")
        man[mac] = {"ip": ip, "name": _s(name, 40), "by": _s(by, 60), "t": st.now()}
        if mac in rm:
            rm.remove(mac)
        st._dirty = True
    st.save()
    return {"ok": True, "mac": mac, "ip": ip}


# ---------------------------------------------------------------- 1.0.48：固定 IP 後立刻換（流量監看的 Windows 電腦）
RENEW_EVERY_S = 600.0
RENEW_KEEP_S = 86400.0


def request_renew(st: Any, sid: str, mac: str, by: str) -> Dict[str, Any]:
    mac = norm_mac(mac)
    if not mac:
        raise HubHTTPError(400, "MAC 格式不對")
    x = _x(st)
    with st.lock:
        x.setdefault("dhcp_renew", {})[mac] = {"site": sid, "t": st.now(), "by": _s(by, 60), "last": 0}
        st._dirty = True
    return {"ok": True}


def _pc_mac(st: Any, sid: str, pc: Dict[str, Any]) -> str:
    from .netsites import sites

    ips = [i for i in re.split(r"[,\s]+", str(pc.get("ip") or "")) if i]
    for m, d in ((sites(st).get(sid) or {}).get("devices") or {}).items():
        if d.get("ip") in ips:
            return m
    return ""


def renew_for(st: Any, did: str, busy_hosts: Iterable[str], b: Dict[str, Any]) -> Dict[str, Any]:
    """流量監看回報時：這台有「固定 IP、但目前的 IP 不一樣、站長要它立刻換」→ 回 renew，叫它重新取得 IP。
    量測中（Lab Control 節點忙）的電腦等量完再換。"""
    from .netsites import sites

    x = _x(st)
    pc = st.pcs.get(did) or {}
    sid = pc.get("site") or ""
    rr = b.get("renew_result")
    if isinstance(rr, dict) and rr.get("mac"):
        m = norm_mac(rr["mac"])
        with st.lock:
            r = (x.get("dhcp_renew") or {}).get(m)
            if r is not None:
                r["result"] = {"ok": bool(rr.get("ok")), "error": _s(rr.get("error"), 200), "t": st.now(),
                               "ip": _s(rr.get("ip"), 45)}
                st._dirty = True
    if sid not in sites(st):
        return {}
    mac = _pc_mac(st, sid, pc)
    if not mac:
        return {}
    req = (x.get("dhcp_renew") or {}).get(mac)
    fixed = dhcp_view(st, sid).get(mac)
    ips = [i for i in re.split(r"[,\s]+", str(pc.get("ip") or "")) if i]
    now = st.now()
    with st.lock:
        if req and (not fixed or fixed["ip"] in ips or now - float(req.get("t") or 0) > RENEW_KEEP_S):
            x["dhcp_renew"].pop(mac, None)                 # 換好了 / 取消固定 / 太久
            st._dirty = True
            return {}
    if not req or not fixed or fixed.get("pending"):
        return {}
    host = str(pc.get("host") or "").lower().rstrip("$")
    if host and host in {h.lower() for h in busy_hosts}:
        with st.lock:
            req["waiting"] = "量測中，等量完再換"
            st._dirty = True
        return {}
    if now - float(req.get("last") or 0) < RENEW_EVERY_S:
        return {}
    with st.lock:
        req["last"] = now
        req.pop("waiting", None)
        st._dirty = True
    return {"renew": {"mac": mac, "from": ips[0] if ips else "", "to": fixed["ip"]}}


def renew_state(st: Any, mac: str) -> Optional[Dict[str, Any]]:
    r = (_x(st).get("dhcp_renew") or {}).get(norm_mac(mac))
    if not r:
        return None
    return {k: r.get(k) for k in ("t", "last", "waiting", "result") if r.get(k) is not None}


def busy_hosts(hub: Any) -> List[str]:
    """Lab Control 量測中的電腦（節點狀態 running / paused / preparing / stopping）。"""
    out = []
    try:
        snap = hub.snapshot()
        for n in snap.get("nodes") or []:
            if n.get("online") and n.get("state") in ("running", "paused", "preparing", "stopping"):
                out += [str(n.get("host") or ""), str(n.get("name") or "")]
    except Exception:  # noqa: BLE001
        pass
    return [h for h in out if h]


@route("PUT", r"/api/netusage/dhcp", auth="owner")
def _dhcp_put(h: Handler) -> None:
    b = h._json_body() or {}
    st = _st(h)
    user = (h.user() or {}).get("username", "")
    res = dhcp_set(st, str(b.get("site") or ""), str(b.get("mac") or ""), str(b.get("ip") or ""),
                   str(b.get("name") or ""), user)
    if b.get("renew") and res.get("ip"):
        request_renew(st, str(b.get("site") or ""), res["mac"], user)
    h._json(res)


@route("POST", r"/api/netusage/dhcp/renew", auth="owner")
def _dhcp_renew(h: Handler) -> None:
    b = h._json_body() or {}
    h._json(request_renew(_st(h), str(b.get("site") or ""), str(b.get("mac") or ""),
                          (h.user() or {}).get("username", "")))


# ---------------------------------------------------------------- 網頁
def _st(h: Handler) -> Any:
    from .netusage import store

    return store(h.hub)


def _lan_ok(st: Any, ip: str) -> bool:
    from .netsites import _in, _main_nets, _nets

    return _in(ip, _nets(_main_nets(st)))


def _self_dev(st: Any, ip: str) -> Optional[Dict[str, Any]]:
    for d in main_devices(st):
        if d.get("ip") == ip:
            return d
    now = st.now()
    for d in (st._rdev_view(now).get("devices") or []):
        if d.get("ip") == ip and d.get("mac") and now - float(d.get("last") or 0) < 1800:
            return d
    return None


def self_view(st: Any, ip: str) -> Dict[str, Any]:
    if not _lan_ok(st, ip):
        return {"ok": False, "why": "not-lan", "ip": ip}
    d = _self_dev(st, ip)
    if d is None:
        return {"ok": False, "why": "unknown", "ip": ip}
    s = state_of(st, "main", d)
    r = registered(st, d["mac"]) or {}
    return {"ok": True, "ip": ip, "mac": d["mac"], "name": r.get("name") or d.get("name") or "", "reg": s,
            "roles": ROLES}


@route("GET", r"/reg", auth=False)
def _page(h: Handler) -> None:
    from pathlib import Path

    h._html((Path(__file__).resolve().parent / "static" / "reg.html").read_text(encoding="utf-8"))


@route("GET", r"/reg/poster")
def _poster(h: Handler) -> None:
    from pathlib import Path

    from .web_nav import with_head

    h._html(with_head((Path(__file__).resolve().parent / "static" / "regposter.html").read_text(encoding="utf-8")))


@route("GET", r"/vendor/qrcode\.js", auth=False)
def _qrjs(h: Handler) -> None:
    from pathlib import Path

    h._send(200, (Path(__file__).resolve().parent / "static" / "vendor" / "qrcode.js").read_bytes(),
            "text/javascript; charset=utf-8", {"Cache-Control": "max-age=86400"})


@route("GET", r"/api/netreg/self", auth=False)
def _self_get(h: Handler) -> None:
    from .netsites import real_ip

    h._json(self_view(_st(h), real_ip(h)))


@route("POST", r"/api/netreg/self", auth=False)
def _self_post(h: Handler) -> None:
    from .netsites import real_ip

    st = _st(h)
    ip = real_ip(h)
    v = self_view(st, ip)
    if not v.get("ok"):
        raise HubHTTPError(403, "請用實驗室的網路（Wi-Fi）打開這一頁" if v.get("why") == "not-lan"
                           else "路由器上還看不到這台設備：等 2 分鐘再試")
    r = register(st, v["mac"], h._json_body() or {}, f"登記頁（{ip}）", "main")
    unblock_soon(st, v["mac"])
    h._json({"ok": True, "reg": r})


@route("GET", r"/api/netreg", auth="any")
def _list(h: Handler) -> None:
    from .netsites import public_sites, sites

    st = _st(h)
    expire_guests(st)
    x = _x(st)
    regs = [dict(v, mac=m, role_text=ROLES.get(v.get("role", ""), "")) for m, v in x["reg"].items()]
    regs.sort(key=lambda r: -float(r.get("t") or 0))
    en = {"main": enforce_cfg(st, "main")}
    for sid in sites(st):
        en[sid] = enforce_cfg(st, sid)
    col = {}
    for s in public_sites(st):
        pc = st.pcs.get(s.get("collector") or "") or {}
        ip = next((i for i in re.split(r"[,\s]+", str(pc.get("ip") or "")) if i), "")
        col[s["id"]] = {"name": s.get("name") or s["id"], "url": f"http://{ip}:{REG_PORT}/" if ip else ""}
    st_ = {k: v for k, v in st.status.items() if k.startswith("netreg_")}
    host = str(st.cfg["nas"].get("host") or "") or (h.headers.get("Host") or "").split(":")[0]
    from . import DEFAULT_PORT

    main_url = f"http://{host}:{DEFAULT_PORT}/reg" if host else "/reg"
    allow = {sid: allow_lines(st, sid) for sid in en}
    h._json({"regs": regs, "enforce": en, "allow": allow, "roles": ROLES, "collector_pages": col, "status": st_, "main_url": main_url,
             "main_name": st.extra.get("main_name") or "本實驗室", "port": REG_PORT})


@route("POST", r"/api/netreg", auth="any")
def _reg_other(h: Handler) -> None:
    b = h._json_body() or {}
    st = _st(h)
    user = (h.user() or {}).get("username", "")
    r = register(st, str(b.get("mac") or ""), b, user, _s(b.get("site"), 40))
    unblock_soon(st, r["mac"])
    h._json({"ok": True, "reg": r})


@route("DELETE", r"/api/netreg/([0-9A-Fa-f:\-]{12,17})", auth="owner")
def _unreg(h: Handler, mac: str) -> None:
    unregister(_st(h), mac)
    h._json({"ok": True})


@route("PUT", r"/api/netreg/enforce", auth="owner")
def _enforce(h: Handler) -> None:
    from .netsites import sites

    b = h._json_body() or {}
    st = _st(h)
    site = str(b.get("site") or "main")
    if site != "main" and site not in sites(st):
        raise HubHTTPError(404, "沒有這間實驗室")
    mon = b.get("monitor")
    h._json({"ok": True, "enforce": set_enforce(st, site, bool(b.get("on")), int(b.get("grace") or GRACE_DEFAULT),
                                                None if mon is None else bool(mon))})


@route("PUT", r"/api/netreg/allow", auth="owner")
def _allow(h: Handler) -> None:
    """1.0.59：白名單 IP {site, text}（一行一個：IP、CIDR 或 起-迄；# 後面是備註）。"""
    from .netsites import sites

    b = h._json_body() or {}
    st = _st(h)
    site = str(b.get("site") or "main")
    if site != "main" and site not in sites(st):
        raise HubHTTPError(404, "沒有這間實驗室")
    lines = set_allow(st, site, b.get("text"))
    x = _x(st)
    blocked = [m for m, bl in x["regblock"].items() if bl.get("site") == "main"]
    if site == "main" and blocked:                       # 已經被停網、在白名單裡的 → 馬上重新讀路由器、解除
        unblock_soon(st, blocked[0])
    try:
        st.audit((h.user() or {}).get("username", ""), "netreg-allow", f"{site} {len(lines)} 行")
    except Exception:  # noqa: BLE001
        pass
    h._json({"ok": True, "site": site, "allow": lines})


@route("POST", r"/api/netreg/pass", auth="owner")
def _pass(h: Handler) -> None:
    """1.0.58：沒監控被停網的電腦放行一天（hours 預設 24；0 = 取消放行；-1 = 永久免監控）。"""
    b = h._json_body() or {}
    st = _st(h)
    mac = norm_mac(b.get("mac"))
    t = grant_pass(st, mac, float(b.get("hours") if b.get("hours") is not None else 24))
    unblock_soon(st, mac)
    try:
        st.audit((h.user() or {}).get("username", ""), "netreg-pass", f"{mac} {b.get('hours', 24)}h")
    except Exception:  # noqa: BLE001
        pass
    h._json({"ok": True, "mac": mac, "until": t})
