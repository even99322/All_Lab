"""1.0.70：實驗室網站的狀態（平台的「網站」分頁）。

Hub 每 5 分鐘檢查一次，結果放在 data/website/：

* **內網**：直接問 qel-web 容器（``LABHUB_WEB_URL``，預設 http://qel-web:8780/api/v1/health）。
* **外網**：用對外網址（例如 https://www.<網域>）問同一個健康檢查，經 Cloudflare Tunnel 回到 NAS——
  通了就代表 Cloudflare、Tunnel、qel-web 都正常。連續 3 次不通 → 通知站長；恢復時再通知一次。
* **訪問量、流量**：qel-web 自己算（每天的頁面瀏覽、不重複訪客、送出的流量、論文壁報下載、登入），
  Hub 帶 gate_secret 去拿（``GET /api/web/_stats``）存起來，留 400 天。這是「經過實驗室網路」的量；
  被 Cloudflare 快取掉的不算。
* **Cloudflare（選填）**：站長在設定填 API token（Zone:Read、Analytics:Read、Cloudflare Tunnel:Read）→
  每 30 分鐘拿 Cloudflare 那邊的每日請求、流量、不重複訪客、被擋的威脅，與網域、Tunnel 的狀態。
* **到期日**：免費網域一年一約，站長填到期日；進入可續約期（預設剩 180 天）、剩 30 / 7 / 1 天、過期時通知站長。
* **Tunnel token**（1.0.72）：站長在設定貼上 Cloudflare Tunnel 的 token（或整行 docker run 指令），存在
  data/tunnel/token（只有 root 讀得到、不進 repo）；qel-tunnel 容器用 ``--token-file`` 讀它，控制代理看到檔案換了就重新啟動。
* **帳號資訊**：註冊用的信箱、管理員、電話、備註——只有站長看得到、只存在 NAS（data/website/config.json），
  不進公開的 repo。

    GET  /website                 → 網頁「網站」
    GET  /api/website             → 狀態（帳號資訊與設定只給站長）
    PUT  /api/website/config      {public_url, domain, registrar, dns_provider, registered, expires, renew_days,
                                   account_email, admin_name, admin_phone, notes, cf_token?, cf_token_clear?}（站長）
    POST /api/website/check       → 馬上檢查一次（同一分鐘內只做一次）
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .server import Handler, HubHTTPError, route

log = logging.getLogger(__name__)

CHECK_S = 300.0
CF_S = 1800.0
MIN_CHECK_GAP_S = 60.0
HISTORY_KEEP_S = 8 * 86400
STATS_KEEP_DAYS = 400
DOWN_ALERT_N = 3                       # 外網連續幾次不通才通知
EXPIRY_MARKS = (30, 7, 1, 0)
CF_API = "https://api.cloudflare.com/client/v4"
UA = "QEL-Hub-Website-Monitor"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_EMAIL = re.compile(r"^[^\s@]{1,64}@[^\s@]{1,190}$")
_STAT_KEYS = ("requests", "pages", "visitors", "bytes", "files", "file_bytes", "logins", "ext_requests")

Fetch = Callable[[str, str, Dict[str, str], Optional[bytes], float, bool], Tuple[int, Dict[str, str], bytes]]


def _s(v: Any, n: int = 120) -> str:
    return re.sub(r"[\x00-\x1f]", "", str(v or "")).strip()[:n]


def _http(method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float,
          direct: bool) -> Tuple[int, Dict[str, str], bytes]:
    """回傳 (狀態碼, 標頭, 內容)；連不上 → 丟 OSError。direct = 不經代理（容器之間）。"""
    req = urllib.request.Request(url, data=body, method=method, headers=dict({"User-Agent": UA}, **headers))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if direct else urllib.request.build_opener()
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        try:
            raw = e.read(65536)
        except Exception:  # noqa: BLE001
            raw = b""
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, raw


def _day(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(t))


class WebsiteStore:
    def __init__(self, data_dir: Path, now: Callable[[], float] = time.time, fetch: Fetch = _http,
                 web_url: Optional[str] = None, gate_secret: Callable[[], str] = lambda: "",
                 notify: Optional[Callable[[str, str], None]] = None,
                 agent_status: Optional[Callable[[], Dict[str, Any]]] = None) -> None:
        self.dir = Path(data_dir) / "website"
        self.tunnel_file = Path(data_dir) / "tunnel" / "token"
        self.now = now
        self.fetch = fetch
        self.web_url = (web_url or os.environ.get("LABHUB_WEB_URL") or "http://qel-web:8780").rstrip("/")
        self.gate_secret = gate_secret
        self.notify = notify
        self.agent_status = agent_status
        self.lock = threading.Lock()
        self.run_lock = threading.Lock()
        self.cfg: Dict[str, Any] = self._read("config.json")
        st = self._read("state.json")
        self.state: Dict[str, Any] = {"history": list(st.get("history") or []), "boots": dict(st.get("boots") or {}),
                                      "cf": dict(st.get("cf") or {}), "alerts": dict(st.get("alerts") or {}),
                                      "containers": dict(st.get("containers") or {}),
                                      "down_n": int(st.get("down_n") or 0), "last": dict(st.get("last") or {})}
        self._checked_at = 0.0
        self._wake = threading.Event()

    # ---- 檔案 ----
    def _read(self, name: str) -> Dict[str, Any]:
        try:
            d = json.loads((self.dir / name).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, name: str, obj: Dict[str, Any]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / name
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(f)

    # ---- 設定 ----
    def zone(self) -> str:
        d = str(self.cfg.get("domain") or "")
        if d:
            return d
        host = urllib.parse.urlsplit(str(self.cfg.get("public_url") or "")).hostname or ""
        return host[4:] if host.startswith("www.") else host

    def configure(self, b: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(b, dict):
            raise HubHTTPError(400, "格式錯誤")
        c = dict(self.cfg)
        if "public_url" in b:
            u = _s(b.get("public_url"), 200).rstrip("/")
            if u and not re.match(r"^https?://[a-z0-9.-]+(:\d{1,5})?$", u, re.I):
                raise HubHTTPError(400, "對外網址要像 https://www.example.org（只到網域，不要路徑）")
            c["public_url"] = u
        if "domain" in b:
            d = _s(b.get("domain"), 200).lower().rstrip(".")
            if d and not _HOST.match(d):
                raise HubHTTPError(400, "網域格式不對（例如 example.org）")
            c["domain"] = d
        for k, n in (("registrar", 60), ("dns_provider", 60), ("admin_name", 80), ("admin_phone", 40)):
            if k in b:
                c[k] = _s(b.get(k), n)
        if "notes" in b:
            c["notes"] = str(b.get("notes") or "").replace("\r", "")[:1000]
        if "account_email" in b:
            e = _s(b.get("account_email"), 254)
            if e and not _EMAIL.match(e):
                raise HubHTTPError(400, "信箱格式不對")
            c["account_email"] = e
        for k in ("registered", "expires"):
            if k in b:
                v = _s(b.get(k), 10)
                if v:
                    if not _DATE.match(v):
                        raise HubHTTPError(400, "日期要是 YYYY-MM-DD")
                    try:
                        _dt.date.fromisoformat(v)
                    except ValueError:
                        raise HubHTTPError(400, f"日期不存在：{v}") from None
                c[k] = v
        if "renew_days" in b:
            try:
                c["renew_days"] = max(1, min(365, int(b.get("renew_days") or 180)))
            except (TypeError, ValueError):
                raise HubHTTPError(400, "可續約天數要是數字") from None
        if b.get("tunnel_token_clear"):
            try:
                self.tunnel_file.unlink()
            except OSError:
                pass
        elif b.get("tunnel_token"):
            self._save_tunnel(str(b.get("tunnel_token")))
        if b.get("cf_token_clear"):
            c.pop("cf_token", None)
            self.state["cf"] = {}
        elif b.get("cf_token"):
            t = _s(b.get("cf_token"), 200)
            if not re.match(r"^[A-Za-z0-9_\-]{20,200}$", t):
                raise HubHTTPError(400, "Cloudflare API token 格式不對")
            c["cf_token"] = t
            self.state["cf"] = {}
        with self.lock:
            self.cfg = c
            self._write("config.json", c)
        self._wake.set()
        return self.config_view()

    def _save_tunnel(self, raw: str) -> None:
        """貼上 token，或整行「docker run … --token eyJ…」都可以。"""
        m = re.search(r"eyJ[A-Za-z0-9+/=_-]{60,4000}", raw.strip())
        if not m:
            raise HubHTTPError(400, "看不懂這個 Tunnel token：要是 eyJ 開頭的一長串（Cloudflare 的 docker run 指令裡 --token 後面那段）")
        tok = m.group(0)
        self.tunnel_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.tunnel_file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(tok + "\n")
        tmp.replace(self.tunnel_file)

    def tunnel_view(self) -> Dict[str, Any]:
        try:
            st = self.tunnel_file.stat()
            return {"has_tunnel_token": True, "tunnel_token_at": st.st_mtime}
        except OSError:
            return {"has_tunnel_token": False, "tunnel_token_at": None}

    def config_view(self) -> Dict[str, Any]:
        c = {k: v for k, v in self.cfg.items() if k != "cf_token"}
        c["has_cf_token"] = bool(self.cfg.get("cf_token"))
        c.update(self.tunnel_view())
        c.setdefault("renew_days", 180)
        return c

    # ---- 檢查 ----
    def _health(self, url: str, direct: bool) -> Dict[str, Any]:
        t0 = time.monotonic()
        out: Dict[str, Any] = {"ok": False}
        try:
            st, hd, raw = self.fetch("GET", url + "/api/v1/health", {"Accept": "application/json"}, None, 12.0, direct)
        except Exception as e:  # noqa: BLE001
            out["error"] = f"連不上：{type(e).__name__} {str(e)[:120]}"
            out["ms"] = round((time.monotonic() - t0) * 1000)
            return out
        out["ms"] = round((time.monotonic() - t0) * 1000)
        out["code"] = st
        try:
            d = json.loads(raw.decode("utf-8"))
        except ValueError:
            d = {}
        if st == 200 and isinstance(d, dict) and d.get("status") == "ok":
            out["ok"] = True
            out["site"] = _s(d.get("site"), 40)
        elif hd.get("cf-mitigated") or (st in (403, 503) and b"challenge" in raw[:20000].lower()):
            out["error"] = "Cloudflare 的機器人防護擋下了檢查（網站本身可能是好的）"
            out["challenged"] = True
        elif st in (502, 530):
            out["error"] = f"Cloudflare 連不到 NAS（{st}）：qel-tunnel 沒在跑，或 Tunnel 的網址設定錯了"
        else:
            out["error"] = f"回應 {st}"
        return out

    def _pull_stats(self) -> Optional[str]:
        sec = self.gate_secret()
        if not sec:
            return "Hub 沒有 gate_secret"
        try:
            st, _, raw = self.fetch("GET", self.web_url + "/api/web/_stats", {"X-QEL-Gate-Stats": sec}, None, 8.0, True)
        except Exception as e:  # noqa: BLE001
            return f"連不上 qel-web：{type(e).__name__}"
        if st != 200:
            return "qel-web 還是舊版（沒有訪問統計），Hub 更新後會自動換新" if st == 404 else f"qel-web 回應 {st}"
        try:
            d = json.loads(raw.decode("utf-8"))
        except ValueError:
            return "qel-web 回應格式錯誤"
        boot = _s(d.get("boot"), 20)
        days = d.get("days") if isinstance(d.get("days"), dict) else {}
        if not boot:
            return "qel-web 回應格式錯誤"
        with self.lock:
            b = self.state["boots"].setdefault(boot, {})
            for day, v in days.items():
                if _DATE.match(str(day)) and isinstance(v, dict):
                    b[str(day)] = {k: max(0, int(v.get(k) or 0)) for k in _STAT_KEYS}
            cut = _day(self.now() - STATS_KEEP_DAYS * 86400)
            for bid in list(self.state["boots"]):
                kept = {k: v for k, v in self.state["boots"][bid].items() if k >= cut}
                if kept:
                    self.state["boots"][bid] = kept
                else:
                    del self.state["boots"][bid]
        return None

    def _cf_get(self, path: str) -> Any:
        st, _, raw = self.fetch("GET", CF_API + path, {"Authorization": "Bearer " + self.cfg["cf_token"]}, None, 15.0,
                                False)
        try:
            d = json.loads(raw.decode("utf-8"))
        except ValueError:
            d = {}
        if st != 200 or not d.get("success"):
            msg = "; ".join(str(e.get("message") or "") for e in (d.get("errors") or []) if isinstance(e, dict))
            raise RuntimeError(f"Cloudflare {st}：{msg or '失敗'}")
        return d.get("result")

    def _pull_cf(self) -> None:
        now = self.now()
        out: Dict[str, Any] = {"time": now, "errors": []}
        zone = self.zone()
        try:
            zs = self._cf_get("/zones?name=" + urllib.parse.quote(zone)) if zone else []
            if not zs:
                raise RuntimeError(f"這個 token 看不到網域 {zone or '（沒填網域）'}")
            z = zs[0]
            out["zone"] = {"id": _s(z.get("id"), 40), "name": _s(z.get("name"), 200), "status": _s(z.get("status"), 20),
                           "plan": _s((z.get("plan") or {}).get("name"), 40),
                           "name_servers": [_s(x, 100) for x in (z.get("name_servers") or [])][:4],
                           "account": _s((z.get("account") or {}).get("id"), 40)}
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"網域：{e}")
            with self.lock:
                self.state["cf"] = out
            return
        zid, acc = out["zone"]["id"], out["zone"]["account"]
        q = ("query($z:string!,$a:Date!,$b:Date!){viewer{zones(filter:{zoneTag:$z}){httpRequests1dGroups("
             "limit:40,orderBy:[date_ASC],filter:{date_geq:$a,date_leq:$b}){dimensions{date}"
             "sum{requests bytes cachedBytes pageViews threats}uniq{uniques}}}}}")
        days: List[Dict[str, Any]] = []
        for span in (29, 6):
            a = _dt.date.fromtimestamp(now) - _dt.timedelta(days=span)
            body = json.dumps({"query": q, "variables": {"z": zid, "a": a.isoformat(),
                                                         "b": _dt.date.fromtimestamp(now).isoformat()}}).encode()
            try:
                st, _, raw = self.fetch("POST", CF_API + "/graphql", {"Authorization": "Bearer " + self.cfg["cf_token"],
                                                                      "Content-Type": "application/json"}, body, 20.0,
                                        False)
                d = json.loads(raw.decode("utf-8"))
                if d.get("errors"):
                    raise RuntimeError("; ".join(str(e.get("message") or "") for e in d["errors"])[:200])
                for g in ((((d.get("data") or {}).get("viewer") or {}).get("zones") or [{}])[0]
                          .get("httpRequests1dGroups") or []):
                    sm, un = g.get("sum") or {}, g.get("uniq") or {}
                    days.append({"date": _s((g.get("dimensions") or {}).get("date"), 10),
                                 "requests": int(sm.get("requests") or 0), "bytes": int(sm.get("bytes") or 0),
                                 "cached_bytes": int(sm.get("cachedBytes") or 0),
                                 "page_views": int(sm.get("pageViews") or 0), "threats": int(sm.get("threats") or 0),
                                 "uniques": int(un.get("uniques") or 0)})
                break
            except Exception as e:  # noqa: BLE001
                if span == 6:
                    out["errors"].append(f"流量統計：{e}")
        out["days"] = days
        try:
            ts = self._cf_get(f"/accounts/{acc}/cfd_tunnel?is_deleted=false") if acc else []
            out["tunnels"] = [{"name": _s(t.get("name"), 80), "status": _s(t.get("status"), 20),
                               "conns_active_at": _s(t.get("conns_active_at"), 40)} for t in (ts or [])][:10]
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"Tunnel：{e}（token 要有 Account → Cloudflare Tunnel → Read）")
        with self.lock:
            self.state["cf"] = out

    def _alert(self, key: str, title: str, body: str) -> None:
        if key in self.state["alerts"]:
            return
        self.state["alerts"][key] = self.now()
        if len(self.state["alerts"]) > 200:
            for k in sorted(self.state["alerts"], key=self.state["alerts"].get)[:100]:
                del self.state["alerts"][k]
        if self.notify is not None:
            try:
                self.notify(title, body)
            except Exception:  # noqa: BLE001
                pass

    def expiry(self) -> Dict[str, Any]:
        exp = str(self.cfg.get("expires") or "")
        rd = int(self.cfg.get("renew_days") or 180)
        out: Dict[str, Any] = {"expires": exp, "registered": str(self.cfg.get("registered") or ""), "renew_days": rd}
        if not exp:
            out["state"] = "unset"
            return out
        today = _dt.date.fromtimestamp(self.now())
        e = _dt.date.fromisoformat(exp)
        left = (e - today).days
        out.update(days_left=left, renew_from=(e - _dt.timedelta(days=rd)).isoformat(),
                   state="expired" if left < 0 else "soon" if left <= 30 else "renew" if left <= rd else "ok")
        return out

    def check(self, force: bool = False) -> bool:
        """做一次檢查；回傳有沒有真的做（太頻繁就略過）。"""
        if not self.run_lock.acquire(blocking=False):
            return False
        try:
            now = self.now()
            if not force and now - self._checked_at < MIN_CHECK_GAP_S:
                return False
            self._checked_at = now
            internal = self._health(self.web_url, True)
            pub = str(self.cfg.get("public_url") or "")
            external = self._health(pub, False) if pub else {"ok": False, "unset": True}
            stats_err = self._pull_stats()
            if self.cfg.get("cf_token") and now - float((self.state.get("cf") or {}).get("time") or 0) >= CF_S:
                self._pull_cf()
            cont: Dict[str, Any] = {}
            if self.agent_status is not None:
                try:
                    a = self.agent_status() or {}
                    cont = {k: a[k] for k in ("web", "tunnel") if isinstance(a.get(k), dict)}
                except Exception:  # noqa: BLE001
                    cont = {}
            with self.lock:
                h = self.state["history"]
                h.append([round(now), 1 if internal.get("ok") else 0,
                          None if external.get("unset") else 1 if external.get("ok") or external.get("challenged") else 0])
                cut = now - HISTORY_KEEP_S
                self.state["history"] = [x for x in h if x[0] >= cut]
                self.state["last"] = {"time": now, "internal": internal, "external": external, "stats_error": stats_err}
                if cont:
                    self.state["containers"] = cont
                if pub:
                    up = bool(external.get("ok") or external.get("challenged"))
                    if up:
                        if self.state["down_n"] >= DOWN_ALERT_N:
                            self._alert(f"up:{round(now)}", "✅ 實驗室網站恢復了", f"{pub} 外面又連得到了")
                        self.state["down_n"] = 0
                    else:
                        self.state["down_n"] += 1
                        if self.state["down_n"] == DOWN_ALERT_N:
                            why = external.get("error") or ""
                            if not internal.get("ok"):
                                why = "qel-web 容器沒有回應（內網也連不到）"
                            self._alert(f"down:{round(now)}", "⚠ 實驗室網站外面連不到", f"{pub}\n{why}")
                ex = self.expiry()
                if ex.get("state") not in (None, "unset"):
                    left, exp = ex["days_left"], ex["expires"]
                    dom = self.zone() or "網域"
                    if left <= ex["renew_days"]:
                        self._alert(f"renew:{exp}", "🗓 網域可以續約了",
                                    f"{dom} 會在 {exp} 到期（剩 {left} 天）。到 DigitalPlat 後台 → 網域 →「續約」。")
                    for m in EXPIRY_MARKS:
                        if left <= m:
                            self._alert(f"exp{m}:{exp}", "⚠ 網域快到期了" if left >= 0 else "⛔ 網域已經過期",
                                        f"{dom} 到期日 {exp}（{'剩 ' + str(left) + ' 天' if left >= 0 else '已過期'}）。"
                                        "過期後外面就連不到網站，請盡快到 DigitalPlat 續約。")
                            break
                self._write("state.json", self.state)
            return True
        finally:
            self.run_lock.release()

    def loop(self) -> None:
        time.sleep(20)
        while True:
            try:
                self.check(force=True)
            except Exception:  # noqa: BLE001
                log.exception("網站檢查失敗")
            self._wake.wait(CHECK_S)
            self._wake.clear()

    # ---- 顯示 ----
    def stats_days(self, n: int = 30) -> List[Dict[str, Any]]:
        tot: Dict[str, Dict[str, int]] = {}
        with self.lock:
            for b in self.state["boots"].values():
                for day, v in b.items():
                    t = tot.setdefault(day, {k: 0 for k in _STAT_KEYS})
                    for k in _STAT_KEYS:
                        t[k] += int(v.get(k) or 0)
        today = _dt.date.fromtimestamp(self.now())
        out = []
        for i in range(n - 1, -1, -1):
            d = (today - _dt.timedelta(days=i)).isoformat()
            out.append(dict({k: 0 for k in _STAT_KEYS}, **tot.get(d, {}), date=d))
        return out

    def _uptime(self, span: float) -> Optional[float]:
        cut = self.now() - span
        xs = [x[2] for x in self.state["history"] if x[0] >= cut and x[2] is not None]
        return round(100.0 * sum(xs) / len(xs), 2) if xs else None

    def view(self, owner: bool) -> Dict[str, Any]:
        now = self.now()
        with self.lock:
            last = json.loads(json.dumps(self.state.get("last") or {}))
            hist = [x for x in self.state["history"] if x[0] >= now - 86400]
            cf = json.loads(json.dumps(self.state.get("cf") or {}))
            cont = dict(self.state.get("containers") or {})
            down_n = self.state["down_n"]
        if cf.get("zone"):
            cf["zone"].pop("account", None)
            cf["zone"].pop("id", None)
        internal, external = last.get("internal") or {}, last.get("external") or {}
        pub = str(self.cfg.get("public_url") or "")
        if not last:
            state, text = "unknown", "還沒檢查過（Hub 啟動後約 20 秒做第一次）"
        elif not internal.get("ok"):
            state, text = "down", "qel-web 容器沒有回應：Container Manager 看 qel-web 有沒有在跑"
        elif not pub:
            state, text = "warn", "內網正常；還沒設定對外網址（下面「設定」）"
        elif external.get("ok"):
            state, text = "up", "正常：外面連得到"
        elif external.get("challenged"):
            state, text = "warn", external.get("error") or ""
        else:
            state = "down" if down_n >= 2 else "warn"
            text = "外面連不到：" + (external.get("error") or "")
        days = self.stats_days(30)
        month = {k: sum(d[k] for d in days) for k in _STAT_KEYS}
        out: Dict[str, Any] = {
            "ok": True, "owner": owner, "time": now, "summary": {"state": state, "text": text},
            "public_url": pub, "domain": self.zone(), "registrar": self.cfg.get("registrar") or "",
            "dns_provider": self.cfg.get("dns_provider") or "", "checked": last.get("time"),
            "internal": internal, "external": external, "stats_error": last.get("stats_error"),
            "uptime": {"24h": self._uptime(86400), "7d": self._uptime(7 * 86400)},
            "history": hist[-300:], "stats": {"days": days, "today": days[-1], "month": month},
            "cf": dict(cf, configured=bool(self.cfg.get("cf_token"))), "containers": cont,
            "expiry": self.expiry(),
        }
        if owner:
            out["account"] = {k: self.cfg.get(k) or "" for k in ("account_email", "admin_name", "admin_phone", "notes")}
            out["config"] = self.config_view()
        return out


# ---------------------------------------------------------------------------------------------- Hub
_CREATE = threading.Lock()


def _notify_owner(hub: Any) -> Callable[[str, str], None]:
    def send(title: str, body: str) -> None:
        from .notify import notifier

        class _H:                                         # notifier() 只需要 .hub
            pass

        h = _H()
        h.hub = hub  # type: ignore[attr-defined]
        notifier(h).notify("website", "", title, body, "/website")   # type: ignore[arg-type]
    return send


def _agent_status(hub: Any) -> Callable[[], Dict[str, Any]]:
    def get() -> Dict[str, Any]:
        con = getattr(hub, "console", None)
        if con is None:
            return {}
        return con.agent.status(timeout=4)
    return get


def store_for(hub: Any) -> WebsiteStore:
    st = getattr(hub, "website_store", None)
    if st is None:
        with _CREATE:
            st = getattr(hub, "website_store", None)
            if st is None:
                st = hub.website_store = WebsiteStore(hub.cfg.data_dir,
                                                      gate_secret=lambda: getattr(hub, "_gate_secret", "") or "",
                                                      notify=_notify_owner(hub), agent_status=_agent_status(hub))
    return st


def start(hub: Any) -> None:
    threading.Thread(target=store_for(hub).loop, name="website", daemon=True).start()


def _user(h: Handler) -> Dict[str, Any]:
    u = h.user()
    if not u.get("username"):
        raise HubHTTPError(403, "要用實驗室帳號登入")
    return u


@route("GET", r"/website/?", auth="any")
def _page(h: Handler) -> None:
    from .web_nav import page

    page(h, "website.html", "website")


@route("GET", r"/api/website", auth="any")
def _view(h: Handler) -> None:
    u = _user(h)
    h._json(store_for(h.hub).view(bool(u.get("owner"))))


@route("PUT", r"/api/website/config", auth="owner")
def _config(h: Handler) -> None:
    out = store_for(h.hub).configure(h._json_body() or {})
    try:
        h.hub.platform.audit(h.user().get("username", ""), "website-config", out.get("domain") or "")
    except Exception:  # noqa: BLE001
        pass
    h._json({"ok": True, "config": out})


@route("POST", r"/api/website/check", auth="any")
def _check(h: Handler) -> None:
    u = _user(h)
    st = store_for(h.hub)
    done = st.check(force=False)
    h._json(dict(st.view(bool(u.get("owner"))), rechecked=done))
