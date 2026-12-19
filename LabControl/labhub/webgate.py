"""1.0.67：實驗室網站的對外入口（qel-web 容器：python -m labhub.webgate）。

外網（Cloudflare Tunnel）只連到這個程式，不會直接連到 Hub。它只做這幾件事：

* 網站畫面：Hub 平台上最新一版的 ``qelweb`` 模組（GitHub ``qelweb-v<版本>`` → NAS），單頁網站，
  找不到的網址回 index.html；``/assets/*`` 有版本雜湊，可以長時間快取（Cloudflare 會幫忙快取，不吃實驗室的流量）。
* 網站內容：``/site-content/*`` → NAS 的網站資料夾 ``site/``（content.json：成員、校友、老師、書目）；
  ``site/public/`` 蓋過網站裡同路徑的檔（照片 /people/…、說明 PDF /software-guides/…）。
  這些不放進公開的 GitHub repo；改內容不用重新發佈網站。
* 登入：``POST /api/web/login``、``POST /api/web/logout``、``GET /api/web/me`` → 轉給 Hub 的平台登入
  （實驗室的論文庫帳號；Hub 依真正的來源 IP 鎖定登入失敗）。
* 1.0.71 網站資料（存在網站資料夾的 ``edits/``，見 webdata.py）：
  ``GET /api/web/people``（公開的成員更新）、``GET|PUT /api/web/profile``、``POST /api/web/profile/avatar``、
  ``GET /api/web/alumni``、``PUT /api/web/alumni/<卡片>``、``POST /api/web/alumni/<卡片>/photo|restore``、
  ``GET|PUT /api/web/roster``、``POST /api/web/roster/merge``、``GET /api/web/audit``、``GET /api/web/media/<檔名>``、
  ``GET|PUT /api/web/storage``（1.0.74：NAS 容量、各類檔案的資料夾與大小、儲存位置規劃）。
* 論文與壁報：``GET /api/web/library`` → 書目（誰都看得到）；``GET /api/web/library/<id>`` → 檔案（要登入）。
  檔案放在 NAS 的網站資料夾 ``library/論文/<學士|碩士|博士>/``、``library/壁報/``，
  檔名 ``<年>[-<月>]_<作者>_<題目>.pdf``；``library/library.json`` 可以改題目、作者、日期或隱藏某個檔。

Hub 只接受這個程式轉來的三個登入網址（帶 ``X-QEL-Gate`` 密碼，Hub 的 data/web/gate_secret），
其他 Hub 功能（控制台、儀器、網路停網…）從外網完全碰不到。

環境變數::

    WEBGATE_PORT        8780
    WEBGATE_HUB         http://labcontrol-hub:8765
    WEBGATE_SITE        /site          Hub 的 data/modules/qelweb（唯讀）
    WEBGATE_CONTENT     /content       NAS 的網站資料夾（唯讀）：site/、library/
    WEBGATE_SECRET      /gate/gate_secret（Hub 的 data/web，唯讀）
    WEBGATE_TRUST       172.16.0.0/12,10.0.0.0/8,127.0.0.0/8   從這些位址來的 CF-Connecting-IP / X-Forwarded-For 才採信
    WEBGATE_CACHE       /tmp/qelweb    解開的網站放這裡

只用標準函式庫。
"""
from __future__ import annotations

import hashlib
import http.server
import ipaddress
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import socketserver
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .webdata import DataError, WebData

log = logging.getLogger("labhub.webgate")

#: Hub 只接受從入口轉來的這幾個網址
GATE_PATHS = {("POST", "/api/platform/login"), ("POST", "/api/platform/logout"), ("GET", "/api/platform/me"),
              ("GET", "/api/platform/users")}      # 1.0.76：站長看 Hub 帳號清單（Hub 只給站長）
GATE_HEADER = "X-QEL-Gate"
IP_HEADER = "X-QEL-Client-IP"
MODULE_ID = "qelweb"
DEGREES = {"學士": "undergraduate", "大學": "undergraduate", "大學部": "undergraduate", "undergraduate": "undergraduate",
           "碩士": "master", "master": "master", "博士": "doctorate", "doctorate": "doctorate", "phd": "doctorate"}
THESIS_DIRS = ("論文", "theses")
POSTER_DIRS = ("壁報", "posters")
FILE_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
MAX_BODY = 8 * 1024
MAX_JSON = 256 * 1024             # 1.0.71：成員名單、個人設定
MAX_IMAGE = 1_000_000 + 1024      # 1.0.71：頭像、校友照片
ME_CACHE_S = 30.0
RATE_PER_MIN = 240


STATS_HEADER = "X-QEL-Gate-Stats"
STATS_DAYS = 3                  # 記憶體裡留幾天（Hub 每 5 分鐘拿走存起來）
STATS_UNIQ_MAX = 200000


class Stats:
    """1.0.70：每天的訪問數字。不重複訪客用「加鹽雜湊的 IP」算，鹽只在記憶體、每次啟動重新產生，IP 不寫到任何地方。"""

    def __init__(self, now: Any = time.time) -> None:
        self.now = now
        self.boot = secrets.token_hex(6)
        self.since = now()
        self._salt = secrets.token_bytes(16)
        self.lock = threading.Lock()
        self.days: Dict[str, Dict[str, Any]] = {}
        self._uniq: Dict[str, set] = {}

    def _day(self) -> str:
        return time.strftime("%Y-%m-%d", time.localtime(self.now()))

    def add(self, kind: str, nbytes: int, ip: str = "", ext: bool = False) -> None:
        """kind：page（打開網頁）/ file（論文壁報）/ login / other。"""
        day = self._day()
        with self.lock:
            d = self.days.get(day)
            if d is None:
                d = self.days[day] = {"requests": 0, "pages": 0, "visitors": 0, "bytes": 0, "files": 0,
                                      "file_bytes": 0, "logins": 0, "ext_requests": 0}
                for k in sorted(self.days)[:-STATS_DAYS]:
                    self.days.pop(k, None)
                    self._uniq.pop(k, None)
            d["requests"] += 1
            d["bytes"] += max(0, int(nbytes))
            if ext:
                d["ext_requests"] += 1
            if kind == "page":
                d["pages"] += 1
                if ip:
                    u = self._uniq.setdefault(day, set())
                    h = hashlib.blake2b(ip.encode("utf-8"), key=self._salt, digest_size=8).digest()
                    if h not in u and len(u) < STATS_UNIQ_MAX:
                        u.add(h)
                        d["visitors"] = len(u)
            elif kind == "file":
                d["files"] += 1
                d["file_bytes"] += max(0, int(nbytes))
            elif kind == "login":
                d["logins"] += 1

    def view(self) -> Dict[str, Any]:
        with self.lock:
            return {"ok": True, "boot": self.boot, "since": self.since, "time": self.now(),
                    "days": {k: dict(v) for k, v in self.days.items()}}


# ---------------------------------------------------------------------------------------------- Hub 這邊
def gate_secret(data_dir: Path) -> str:
    """Hub 的 data/web/gate_secret：沒有就建一個（qel-web 容器唯讀掛載 data/web）。"""
    d = Path(data_dir) / "web"
    f = d / "gate_secret"
    try:
        s = f.read_text(encoding="utf-8").strip()
        if len(s) >= 32:
            return s
    except OSError:
        pass
    d.mkdir(parents=True, exist_ok=True)
    s = secrets.token_hex(32)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(s, encoding="utf-8")
    os.replace(tmp, f)
    return s


def valid_ip(v: str) -> str:
    v = (v or "").strip()
    try:
        return str(ipaddress.ip_address(v))
    except ValueError:
        return ""


# ---------------------------------------------------------------------------------------------- 論文、壁報
def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1000):03d}Z"


def _date_ok(d: str) -> bool:
    m = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", d or "")
    if not m:
        return False
    y, mo, da = int(m.group(1)), m.group(2), m.group(3)
    if not 1000 <= y <= 9999:
        return False
    if mo is not None and not 1 <= int(mo) <= 12:
        return False
    if da is not None:
        import calendar

        return 1 <= int(da) <= calendar.monthrange(y, int(mo))[1]
    return True


def parse_name(stem: str) -> Dict[str, str]:
    """「2023_王小明_題目」/「2023-06_王小明_題目」→ {date, author, title}；格式不對 → title = 整個檔名。"""
    parts = re.split(r"[_＿]", stem, maxsplit=2)
    if len(parts) == 3 and _date_ok(parts[0].strip()):
        return {"date": parts[0].strip(), "author": parts[1].strip(), "title": parts[2].strip()}
    m = re.match(r"(\d{4})", stem)
    return {"date": m.group(1) if m else "", "author": "", "title": stem.strip()}


class Library:
    """NAS 網站資料夾的 library/：掃描檔案 → 書目（每 60 秒最多掃一次）。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._at = 0.0
        self._items: Dict[str, Dict[str, Any]] = {}
        self.lock = threading.Lock()

    def _overrides(self) -> Dict[str, Dict[str, Any]]:
        try:
            d = json.loads((self.root / "library.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}
        f = d.get("files") if isinstance(d, dict) else None
        return {str(k).replace("\\", "/"): v for k, v in (f or {}).items() if isinstance(v, dict)}

    def _scan(self) -> Dict[str, Dict[str, Any]]:
        over = self._overrides()
        out: Dict[str, Dict[str, Any]] = {}
        if not self.root.is_dir():
            return out
        for p in sorted(self.root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in FILE_EXT or p.name.startswith((".", "~")):
                continue
            rel = p.relative_to(self.root).as_posix()
            top = rel.split("/", 1)[0]
            if top in THESIS_DIRS:
                kind = "thesis"
                sub = rel.split("/")[1] if rel.count("/") >= 2 else ""
                degree = DEGREES.get(sub.lower(), DEGREES.get(sub, ""))
            elif top in POSTER_DIRS:
                kind, degree = "poster", ""
            else:
                continue
            meta = dict(parse_name(p.stem))
            o = over.get(rel) or {}
            if o.get("hidden"):
                continue
            for k in ("title", "author", "date"):
                if isinstance(o.get(k), str) and o[k].strip():
                    meta[k] = o[k].strip()
            if kind == "thesis" and str(o.get("degree") or "") in ("undergraduate", "master", "doctorate"):
                degree = o["degree"]
            if kind == "thesis" and not degree:
                continue                                  # 學位不知道：不列（放到 論文/學士|碩士|博士/）
            if not _date_ok(meta["date"]):
                continue
            st = p.stat()
            iid = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]
            out[iid] = {"id": iid, "rel": rel, "kind": kind, "degree": degree, "title": meta["title"][:500],
                        "author": (meta["author"] or "—")[:300], "date": meta["date"], "bytes": st.st_size,
                        "mtime": st.st_mtime, "name": p.name}
        return out

    def items(self) -> Dict[str, Dict[str, Any]]:
        with self.lock:
            if time.time() - self._at > 60:
                try:
                    self._items = self._scan()
                except OSError as e:
                    log.warning("掃描論文資料夾失敗：%s", e)
                self._at = time.time()
            return self._items

    def view(self) -> Dict[str, Any]:
        """網站的格式：qel-approved-thesis-bibliography（論文）＋ posters（壁報）＋ files（檔案大小）。"""
        recs, posters, files = [], [], {}
        for it in sorted(self.items().values(), key=lambda x: (x["date"], x["title"]), reverse=True):
            t = _iso(it["mtime"])
            if it["kind"] == "thesis":
                recs.append({"id": it["id"], "title": it["title"], "author": it["author"], "date": it["date"],
                             "degree": it["degree"], "consentedAt": t, "publishedAt": t})
            else:
                posters.append({"id": it["id"], "title": it["title"], "author": it["author"], "date": it["date"]})
            files[it["id"]] = {"bytes": it["bytes"], "name": it["name"], "url": f"/api/web/library/{it['id']}"}
        return {"format": "qel-approved-thesis-bibliography", "version": 1, "records": recs, "posters": posters,
                "files": files}

    def path(self, iid: str) -> Optional[Tuple[Path, Dict[str, Any]]]:
        it = self.items().get(iid)
        if not it:
            return None
        p = (self.root / it["rel"]).resolve()
        try:
            p.relative_to(self.root.resolve())
        except ValueError:
            return None
        return (p, it) if p.is_file() else None


# ---------------------------------------------------------------------------------------------- 網站畫面
class Site:
    """Hub 平台上的 qelweb 模組（data/modules/qelweb/<版本>/*.zip）→ 解開到快取資料夾，換版時自動換。"""

    def __init__(self, modules: Path, cache: Path) -> None:
        self.modules = Path(modules)
        self.cache = Path(cache)
        self.version = ""
        self.dir: Optional[Path] = None
        self._at = 0.0
        self.lock = threading.Lock()

    @staticmethod
    def _vkey(v: str) -> tuple:
        return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", v))

    def _latest(self) -> Optional[Tuple[str, Path]]:
        best: Optional[Tuple[str, Path]] = None
        if not self.modules.is_dir():
            return None
        for d in self.modules.iterdir():
            if not d.is_dir() or not re.fullmatch(r"\d+(?:\.\d+){1,3}", d.name):
                continue
            z = next((p for p in sorted(d.glob("*.zip"))), None)
            if z is not None and (best is None or self._vkey(d.name) > self._vkey(best[0])):
                best = (d.name, z)
        return best

    def current(self) -> Optional[Path]:
        with self.lock:
            if time.time() - self._at < 30 and self.dir is not None:
                return self.dir
            self._at = time.time()
            lt = self._latest()
            if lt is None:
                return self.dir
            ver, z = lt
            if ver == self.version and self.dir is not None:
                return self.dir
            out = self.cache / ver
            try:
                if not (out / "index.html").is_file():
                    tmp = self.cache / f".{ver}.tmp"
                    shutil.rmtree(tmp, ignore_errors=True)
                    tmp.mkdir(parents=True)
                    with zipfile.ZipFile(z) as zf:
                        names = [n for n in zf.namelist() if not n.endswith("/")]
                        idx = sorted((n for n in names if n == "index.html" or n.endswith("/index.html")),
                                     key=lambda n: n.count("/"))
                        strip = idx[0][:-len("index.html")] if idx else ""     # index.html 所在的資料夾 = 網站
                        for n in names:
                            if strip and not n.startswith(strip):
                                continue
                            rel = n[len(strip):]
                            if not rel or rel.startswith("/") or ".." in rel.split("/") or rel == "qel-module.json":
                                continue
                            dst = tmp / rel
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            with zf.open(n) as src, open(dst, "wb") as f:
                                shutil.copyfileobj(src, f)
                    if not (tmp / "index.html").is_file():
                        raise ValueError("網站 zip 裡沒有 index.html")
                    shutil.rmtree(out, ignore_errors=True)
                    os.replace(tmp, out)
                old = self.dir
                self.version, self.dir = ver, out
                log.info("網站：%s", ver)
                if old is not None and old != out:
                    shutil.rmtree(old, ignore_errors=True)
            except (OSError, ValueError, zipfile.BadZipFile) as e:
                log.warning("解開網站 %s 失敗：%s", ver, e)
            return self.dir


# ---------------------------------------------------------------------------------------------- 入口
class Gate:
    def __init__(self, hub: str, site: Site, content: Path, secret_file: Path,
                 trust: Iterable[str] = ("172.16.0.0/12", "10.0.0.0/8", "127.0.0.0/8", "::1/128"),
                 edits: Optional[Path] = None) -> None:
        self.hub = hub.rstrip("/")
        self.site = site
        self.content = Path(content)
        self.library = Library(self.content / "library")
        self.secret_file = Path(secret_file)
        self.trust = [ipaddress.ip_network(t.strip(), strict=False) for t in trust if t.strip()]
        self._rate: Dict[str, List[float]] = {}
        self.lock = threading.Lock()
        self.stats = Stats()
        self.data = WebData(Path(edits) if edits else self.content / "edits", self.content)
        self._me: Dict[str, Tuple[float, Optional[Dict[str, Any]]]] = {}

    def secret(self) -> str:
        try:
            return self.secret_file.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def client_ip(self, remote: str, headers: Any) -> str:
        """Cloudflare / 反向代理（在信任的位址）轉來的才看 CF-Connecting-IP、X-Forwarded-For。"""
        try:
            ra = ipaddress.ip_address(remote)
        except ValueError:
            return remote
        if any(ra in n for n in self.trust):
            for h in ("CF-Connecting-IP", "X-Forwarded-For"):
                v = valid_ip(str(headers.get(h) or "").split(",")[0])
                if v:
                    return v
        return str(ra)

    def allow(self, ip: str) -> bool:
        now = time.time()
        with self.lock:
            q = [t for t in self._rate.get(ip, []) if now - t < 60]
            q.append(now)
            self._rate[ip] = q
            if len(self._rate) > 5000:
                self._rate = {k: v for k, v in self._rate.items() if v and now - v[-1] < 60}
            return len(q) <= RATE_PER_MIN

    def hub_call(self, method: str, path: str, ip: str, cookie: str = "", body: Optional[bytes] = None,
                 ua: str = "") -> Tuple[int, Dict[str, str], bytes]:
        if (method, path) not in GATE_PATHS:
            raise ValueError("不能轉送這個網址")
        req = urllib.request.Request(self.hub + path, data=body, method=method)
        req.add_header(GATE_HEADER, self.secret())
        req.add_header(IP_HEADER, ip)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if cookie:
            req.add_header("Cookie", cookie)
        if ua:
            req.add_header("User-Agent", ua[:200])
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(1 << 20)
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read(1 << 20)

    def me(self, cookie: str, ip: str, fresh: bool = False) -> Optional[Dict[str, Any]]:
        """登入的帳號（含網站角色、卡片）；停權或已轉校友的個人帳號 → 當作沒登入。同一個 cookie 30 秒內不重問 Hub。"""
        if not cookie:
            return None
        key = hashlib.sha256(cookie.encode("utf-8")).hexdigest()
        now = time.time()
        with self.lock:
            hit = self._me.get(key)
        if hit and not fresh and now - hit[0] < ME_CACHE_S:
            return dict(hit[1]) if hit[1] else None
        u = self._hub_me(cookie, ip)
        if u is not None:
            w = self.data.who(u)
            if w["role"] != "owner" and w["status"] in ("alumni", "suspended"):
                u = None
            else:
                u.update(role=w["role"], card=w["card"])
        with self.lock:
            if len(self._me) > 2000:
                self._me.clear()
            self._me[key] = (now, u)
        return dict(u) if u else None

    def forget(self, cookie: str) -> None:
        with self.lock:
            self._me.pop(hashlib.sha256(cookie.encode("utf-8")).hexdigest(), None)

    def _hub_me(self, cookie: str, ip: str) -> Optional[Dict[str, Any]]:
        try:
            st, _h, b = self.hub_call("GET", "/api/platform/me", ip, cookie)
        except OSError:
            return None
        if st != 200:
            return None
        try:
            d = json.loads(b.decode("utf-8"))
        except ValueError:
            return None
        if d.get("kind") != "user":
            return None
        u = d.get("user") or {}
        return {"username": str(u.get("username") or ""), "display_name": str(u.get("display_name") or ""),
                "owner": bool(u.get("owner"))}


def _hub_cookie(raw: str) -> str:
    """瀏覽器的 Cookie 只取 Hub 的登入 cookie 轉給 Hub（不轉別的）。"""
    from http import cookies

    c = cookies.SimpleCookie()
    try:
        c.load(raw or "")
    except cookies.CookieError:
        return ""
    m = c.get("labhub_token")
    return f"labhub_token={m.coded_value}" if m is not None and m.value.startswith("u_") else ""


class GateHandler(http.server.BaseHTTPRequestHandler):
    server_version = "QELWeb"
    sys_version = ""
    gate: Gate

    _kind = "other"
    _sent = 0

    def log_message(self, fmt: str, *args: Any) -> None:     # noqa: D401
        log.debug("%s %s", self.client_address[0], fmt % args)

    @property
    def ip(self) -> str:
        return self.gate.client_ip(self.client_address[0], self.headers)

    @property
    def https(self) -> bool:
        return (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" or bool(self.headers.get("CF-Ray"))

    def _common(self, cache: str = "no-store") -> None:
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        if self.https:
            self.send_header("Strict-Transport-Security", "max-age=31536000")

    def _send(self, code: int, body: bytes, ctype: str, cache: str = "no-store",
              extra: Optional[List[Tuple[str, str]]] = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self._common(cache)
        for k, v in extra or []:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
            self._sent += len(body)

    def _json(self, obj: Any, code: int = 200, extra: Optional[List[Tuple[str, str]]] = None) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                   extra=extra)

    def _body(self, limit: int = MAX_BODY) -> bytes:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n > limit:
            raise ValueError("資料太大")
        return self.rfile.read(n) if n > 0 else b""

    # ---- 分派 ----------------------------------------------------------------------------------
    def _from_cf(self) -> bool:
        return bool(self.headers.get("CF-Ray") or self.headers.get("CF-Connecting-IP"))

    def _route(self, method: str) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/web/_stats":                       # 1.0.70：只給 Hub（帶 gate_secret、不是經 Cloudflare 來的）
            sec = self.gate.secret()
            got = self.headers.get(STATS_HEADER) or ""
            if method == "GET" and sec and not self._from_cf() and secrets.compare_digest(got, sec):
                self._json(self.gate.stats.view())
            else:
                self._json({"ok": False, "error": "沒有這個網址"}, 404)
            return
        if not self.gate.allow(self.ip):
            self._json({"ok": False, "error": "太多請求，請稍後再試"}, 429)
            return
        self._kind, self._sent = "other", 0
        try:
            self._dispatch(method, path)
        finally:
            if path != "/api/v1/health":                    # Hub 自己的健康檢查不算
                try:
                    self.gate.stats.add(self._kind, self._sent, self.ip, self._from_cf())
                except Exception:  # noqa: BLE001
                    pass

    def _dispatch(self, method: str, path: str) -> None:
        try:
            if path == "/api/v1/health":
                self._json({"status": "ok", "service": "qel-lab-academy", "api_version": "v1",
                            "site": self.gate.site.version or ""})
            elif path.startswith("/api/web/"):
                self._api(method, path)
            elif path.startswith("/api/"):
                self._json({"ok": False, "error": "沒有這個網址"}, 404)
            elif method != "GET":
                self._json({"ok": False, "error": "不支援"}, 405)
            elif path.startswith("/site-content/"):
                self._content(path[len("/site-content/"):])
            else:
                self._static(path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ValueError as e:
            self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            log.exception("%s %s", method, path)
            self._json({"ok": False, "error": type(e).__name__}, 500)

    def do_GET(self) -> None:  # noqa: N802
        self._route("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._route("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._route("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._route("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._route("DELETE")

    # ---- API ------------------------------------------------------------------------------------
    def _api(self, method: str, path: str) -> None:
        g = self.gate
        cookie = _hub_cookie(self.headers.get("Cookie", ""))
        if (method, path) == ("POST", "/api/web/login"):
            try:
                b = json.loads(self._body().decode("utf-8") or "{}")
            except ValueError:
                raise ValueError("JSON 格式錯誤") from None
            body = json.dumps({"username": str(b.get("username") or "")[:100],
                               "password": str(b.get("password") or "")[:200],
                               "code": str(b.get("code") or "")[:20],
                               "client": "實驗室網站"}).encode("utf-8")
            st, hd, raw = g.hub_call("POST", "/api/platform/login", self.ip, body=body,
                                     ua=self.headers.get("User-Agent", ""))
            try:
                d = json.loads(raw.decode("utf-8"))
            except ValueError:
                d = {}
            if st == 200 and d.get("token"):
                self._kind = "login"
                u = d.get("user") or {}
                user = {"username": str(u.get("username", "")), "display_name": str(u.get("display_name", "")),
                        "owner": bool(u.get("owner"))}
                w = g.data.who(user)
                hub_ck = "labhub_token=" + urllib.parse.quote(str(d["token"]))
                if w["role"] != "owner" and w["status"] in ("alumni", "suspended"):
                    try:                                       # 已轉校友 / 停權：不能登入網站
                        g.hub_call("POST", "/api/platform/logout", self.ip, hub_ck, body=b"{}")
                    except OSError:
                        pass
                    self._json({"ok": False, "reason": "not-allowed",
                                "error": "這個帳號已轉為校友" if w["status"] == "alumni" else "這個帳號已停權"}, 403)
                    return
                user.update(role=w["role"], card=w["card"])
                ck = f"labhub_token={urllib.parse.quote(str(d['token']))}; Path=/; Max-Age={30 * 86400}; HttpOnly; " \
                     f"SameSite=Lax" + ("; Secure" if self.https else "")
                self._json({"ok": True, "user": user}, extra=[("Set-Cookie", ck)])
                return
            reason = "locked" if st == 429 else "not-allowed" if st == 403 else "unavailable" if st >= 500 \
                else "invalid"
            self._json({"ok": False, "reason": reason, "error": str(d.get("error") or "")[:200]},
                       st if st in (400, 401, 403, 429) else 502)
        elif (method, path) == ("POST", "/api/web/logout"):
            if cookie:
                g.forget(cookie)
                try:
                    g.hub_call("POST", "/api/platform/logout", self.ip, cookie, body=b"{}")
                except OSError:
                    pass
            self._json({"ok": True}, extra=[("Set-Cookie", "labhub_token=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")])
        elif (method, path) == ("GET", "/api/web/me"):
            u = g.me(cookie, self.ip)
            self._json({"ok": True, "user": u} if u else {"ok": False, "user": None}, 200 if u else 401)
        elif (method, path) == ("GET", "/api/web/library"):
            self._json(g.library.view())
        elif method == "GET" and re.fullmatch(r"/api/web/library/[0-9a-f]{16}", path):
            if g.me(cookie, self.ip) is None:
                if "text/html" in (self.headers.get("Accept") or ""):      # 從網頁點連結：先去登入，登入後回來
                    self.send_response(302)
                    self.send_header("Location", "/login?next=" + urllib.parse.quote(path, safe=""))
                    self.send_header("Content-Length", "0")
                    self._common()
                    self.end_headers()
                    return
                self._json({"ok": False, "error": "要先登入才能下載"}, 401)
                return
            found = g.library.path(path.rsplit("/", 1)[1])
            if found is None:
                self._json({"ok": False, "error": "沒有這個檔案"}, 404)
                return
            self._kind = "file"
            self._file(found[0], attach=found[1]["name"], cache="private, no-store")
        elif not self._data_api(method, path, cookie):
            self._json({"ok": False, "error": "沒有這個網址"}, 404)

    # ---- 1.0.71：網站資料 ------------------------------------------------------------------------
    def _same_origin(self) -> bool:
        o = self.headers.get("Origin")
        if not o:
            return True
        host = urllib.parse.urlsplit(o).netloc.lower()
        return host == str(self.headers.get("Host") or "").lower()

    def _jbody(self) -> Dict[str, Any]:
        try:
            b = json.loads(self._body(MAX_JSON).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            raise DataError(400, "JSON 格式錯誤", "validation") from None
        if not isinstance(b, dict):
            raise DataError(400, "JSON 格式錯誤", "validation")
        return b

    def _data_api(self, method: str, path: str, cookie: str) -> bool:
        g, D = self.gate, self.gate.data
        m = re.fullmatch(r"/api/web/media/([a-z0-9][a-z0-9-]{0,100}\.(?:png|jpg|webp))", path)
        if method == "GET" and m:
            f = D.media(m.group(1))
            if f is None:
                self._json({"ok": False, "error": "沒有這個檔案"}, 404)
            else:
                self._file(f, cache="public, max-age=31536000, immutable")
            return True
        if (method, path) == ("GET", "/api/web/people"):
            self._json(D.public())
            return True
        routes = (("GET", r"/api/web/profile"), ("PUT", r"/api/web/profile"), ("POST", r"/api/web/profile/avatar"),
                  ("GET", r"/api/web/alumni"), ("PUT", r"/api/web/alumni/([^/]{1,80})"),
                  ("POST", r"/api/web/alumni/([^/]{1,80})/photo"), ("POST", r"/api/web/alumni/([^/]{1,80})/restore"),
                  ("POST", r"/api/web/alumni/([^/]{1,80})/approve"), ("POST", r"/api/web/alumni/([^/]{1,80})/reject"),
                  ("GET", r"/api/web/roster"), ("PUT", r"/api/web/roster"), ("POST", r"/api/web/roster/merge"),
                  ("GET", r"/api/web/audit"),
                  ("GET", r"/api/web/storage"), ("PUT", r"/api/web/storage"), ("GET", r"/api/web/accounts"))
        hit = None
        for mth, rx in routes:
            mm = re.fullmatch(rx, path)
            if mm and mth == method:
                hit = (rx, urllib.parse.unquote(mm.group(1)) if mm.groups() else "")
                break
        if hit is None:
            return False
        rx, arg = hit
        if method != "GET" and not self._same_origin():
            self._json({"ok": False, "error": "不接受從別的網站送來的修改"}, 403)
            return True
        user = g.me(cookie, self.ip)
        if user is None:
            self._json({"ok": False, "reason": "signed-out", "error": "要先登入"}, 401)
            return True
        w = {"role": user.get("role"), "card": user.get("card"), "status": "active"}
        try:
            if rx == r"/api/web/profile" and method == "GET":
                out: Any = D.profile_get(user, w)
            elif rx == r"/api/web/profile":
                b = self._jbody()
                out = D.profile_put(user, w, b.get("revision"), b.get("data"))
                g.forget(cookie)                                   # 新成員：卡片 id 剛產生
            elif rx == r"/api/web/profile/avatar":
                out = {"ok": True, "url": D.avatar_put(user, w, self._body(MAX_IMAGE))}
            elif rx == r"/api/web/alumni":
                out = D.alumni_view(w)
            elif rx.endswith("/photo"):
                if w["role"] not in ("alumni", "owner", "staff"):
                    raise DataError(403, "只有校友共用帳號與工作人員可以改校友卡片", "forbidden")
                if arg not in D.alumni_ids():
                    raise DataError(404, "沒有這張校友卡片", "missing")
                out = {"ok": True, "url": D.save_image("a-" + hashlib.sha1(arg.encode()).hexdigest()[:8],
                                                        self._body(MAX_IMAGE))}
            elif rx.endswith("/restore"):
                out = D.alumni_restore(user, w, arg, self._jbody().get("at"))
            elif rx.endswith("/approve") or rx.endswith("/reject"):
                out = D.alumni_review(user, w, arg, rx.endswith("/approve"))
            elif rx.startswith(r"/api/web/alumni/"):
                b = self._jbody()
                out = D.alumni_put(user, w, arg, b.get("fields"), b.get("version"))
            elif rx == r"/api/web/roster" and method == "GET":
                if not D.is_staff(w):
                    raise DataError(403, "只有工作人員可以管理成員", "forbidden")
                out = dict(D.roster(), ok=True, writable=D.writable(), alumniAccount=D.alumni_account,
                           duplicates=D.duplicates())
            elif rx == r"/api/web/roster/merge":
                b = self._jbody()
                out = dict(D.merge(user, w, b.get("from"), b.get("into")), ok=True, duplicates=D.duplicates())
                with g.lock:
                    g._me.clear()
            elif rx == r"/api/web/roster":
                b = self._jbody()
                out = dict(D.roster_put(user, w, b.get("revision"), b.get("people")), ok=True)
                with g.lock:
                    g._me.clear()                                  # 角色、狀態改了 → 重新判斷
            elif rx == r"/api/web/accounts":
                if not D.is_staff(w):
                    raise DataError(403, "只有工作人員可以看", "forbidden")
                fresh: Optional[List[Dict[str, Any]]] = None
                if user.get("owner"):                              # 站長：向 Hub 拿最新的帳號清單（存一份給工作人員看）
                    try:
                        st, _h, b = g.hub_call("GET", "/api/platform/users", self.ip, cookie)
                        if st == 200:
                            fresh = list((json.loads(b.decode("utf-8")) or {}).get("users") or [])
                    except (OSError, ValueError):
                        fresh = None
                out = D.accounts_view(fresh)
            elif rx == r"/api/web/storage" and method == "GET":
                if not D.is_staff(w):
                    raise DataError(403, "只有工作人員可以看", "forbidden")
                out = D.storage_view(fresh="fresh=1" in (urllib.parse.urlsplit(self.path).query or ""))
            elif rx == r"/api/web/storage":
                out = D.storage_put(user, w, self._jbody().get("locations"))
            else:
                if not D.is_staff(w):
                    raise DataError(403, "只有工作人員可以看", "forbidden")
                out = {"ok": True, "entries": D.audit_tail()}
        except DataError as e:
            self._json({"ok": False, "reason": e.reason, "error": str(e)}, e.code)
            return True
        except ValueError as e:
            self._json({"ok": False, "reason": "validation", "error": str(e)}, 413)
            return True
        self._json(out)
        return True

    # ---- 檔案 -----------------------------------------------------------------------------------
    def _file(self, p: Path, attach: str = "", cache: str = "no-cache") -> None:
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        size = p.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self._common(cache)
        if attach:
            q = urllib.parse.quote(attach)
            self.send_header("Content-Disposition", f"inline; filename*=UTF-8''{q}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(p, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 256 * 1024)
        self._sent += size

    @staticmethod
    def _safe(root: Path, rel: str) -> Optional[Path]:
        rel = urllib.parse.unquote(rel).lstrip("/")
        if not rel or "\\" in rel or any(x in ("..", "") or x.startswith(".") for x in rel.split("/")):
            return None
        p = (root / rel).resolve()
        try:
            p.relative_to(root.resolve())
        except ValueError:
            return None
        return p if p.is_file() else None

    def _content(self, rel: str) -> None:
        p = self._safe(self.gate.content / "site", rel)
        if p is None:
            self._json({"ok": False, "error": "沒有這個檔案"}, 404)
            return
        self._file(p, cache="public, max-age=300")

    def _static(self, path: str) -> None:
        root = self.gate.site.current()
        if root is None:
            self._send(503, "實驗室網站還沒有發佈（Hub 控制台 → 從 GitHub 取得新版）".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return
        rel = path.lstrip("/")
        # NAS 網站資料夾的 site/public/ 蓋過網站裡同路徑的檔（照片、說明 PDF 不放在公開的 repo）
        p = (self._safe(self.gate.content / "site" / "public", rel) or self._safe(root, rel)) if rel else None
        if p is not None:
            cache = "public, max-age=31536000, immutable" if rel.startswith("assets/") else "public, max-age=300"
            self._file(p, cache=cache)
            return
        if rel.startswith("assets/") or (Path(rel).suffix and Path(rel).suffix.lower() not in (".html",)):
            self._json({"ok": False, "error": "沒有這個檔案"}, 404)
            return
        self._kind = "page"
        self._file(root / "index.html", cache="no-cache")              # 單頁網站：其他網址都給 index.html


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(gate: Gate, host: str = "0.0.0.0", port: int = 8780) -> _Server:
    handler = type("H", (GateHandler,), {"gate": gate})
    return _Server((host, port), handler)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    env = os.environ.get
    site = Site(Path(env("WEBGATE_SITE", "/site")), Path(env("WEBGATE_CACHE", "/tmp/qelweb")))
    gate = Gate(env("WEBGATE_HUB", "http://labcontrol-hub:8765"), site, Path(env("WEBGATE_CONTENT", "/content")),
                Path(env("WEBGATE_SECRET", "/gate/gate_secret")),
                (env("WEBGATE_TRUST") or "172.16.0.0/12,10.0.0.0/8,127.0.0.0/8,::1/128").split(","),
                Path(env("WEBGATE_EDITS", "/edits")))
    port = int(env("WEBGATE_PORT", "8780"))
    srv = make_server(gate, "0.0.0.0", port)
    log.info("實驗室網站入口：:%s → Hub %s", port, gate.hub)
    srv.serve_forever()


if __name__ == "__main__":
    main()
