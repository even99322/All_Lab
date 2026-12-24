"""0.3.0：背景監控——取代單獨的「流量監看」程式與模擬工具的 HFSS 回報（不用 Qt，背景執行緒）。

* 網路：內嵌流量監看（repo 的 NetMeter/netmeter）的 Agent，每 30 秒讀網卡計數、每分鐘回報 Hub
  /api/netusage/report。Hub 的「強制監控」靠這個判斷這台電腦有沒有在監看；沒有 → 寬限後停網。
  資料放 <QELApp 設定資料夾>/netmeter；第一次會沿用舊流量監看的裝置代號（Hub 上的紀錄接得上）。
  這台還開著舊的流量監看（控制埠 47630 有回應）→ 不重複回報，交給它，等它解除安裝後自動接手。
  以使用者身分執行：Windows 的「內網 / 外網 / VPN 分流」（ETW）、改 hosts、自動換 IP 要系統管理員，沒有就略過。
* HFSS：這台有裝 Ansys / 開著 AEDT 才回報（每 30 秒，psutil 找 ansysedt.exe）到 /api/hfss/usage（source = qelapp）；
  Hub 輪到這台時用 Ansys 內附的 lmutil 查授權伺服器（lmstat -a），原始輸出送回 /api/hfss/lmstat——
  沒用模擬工具、直接開 AEDT 的人也看得到。
"""
from __future__ import annotations

import getpass
import glob
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import __version__
from .config import home

NM_PORT = 47631            # 內嵌的流量監看的控制埠（舊的流量監看是 47630；兩個可以同時存在）
OLD_PORT = 47630
HFSS_EVERY = 30.0          # Hub 90 秒沒收到算離線
HFSS_RECHECK = 600.0       # 沒有 Ansys 的電腦多久再看一次
AEDT_NAMES = ("ansysedt.exe", "ansysedt")
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
log = logging.getLogger("qelapp.monitor")


def version_tag() -> str:
    """回報給 Hub 的版本（Hub 的設備表顯示「桌面版 v…」）。"""
    return f"QELApp {__version__}"


def _netmeter_path() -> None:
    """原始碼執行 / 測試：repo 的 NetMeter/ 加進 sys.path（打包版已經收進去）。"""
    nm = Path(__file__).resolve().parents[2] / "NetMeter"
    if (nm / "netmeter").is_dir() and str(nm) not in sys.path:
        sys.path.append(str(nm))


def old_netmeter_dirs() -> List[Path]:
    if sys.platform == "win32":
        return [Path(os.environ.get("PROGRAMDATA") or r"C:\ProgramData") / "QELNetMeter"]
    if sys.platform == "darwin":
        return [Path.home() / "Library" / "Application Support" / "QELNetMeter"]
    return [Path.home() / ".qelnetmeter"]


def adopt_old_state(dst: Path, candidates: Optional[List[Path]] = None) -> bool:
    """第一次：把舊流量監看的 state.json（裝置代號、最近的用量）複製過來 → Hub 上還是同一台。"""
    if (dst / "state.json").exists():
        return False
    for d in candidates if candidates is not None else old_netmeter_dirs():
        f = d / "state.json"
        try:
            if f.is_file() and json.loads(f.read_text(encoding="utf-8-sig")).get("id"):
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst / "state.json")
                return True
        except (OSError, ValueError, AttributeError):
            continue
    return False


def _ask(port: int, cmd: str = "status", timeout: float = 1.5) -> Optional[Dict[str, Any]]:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
            s.sendall((json.dumps({"cmd": cmd}) + "\n").encode("utf-8"))
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        d = json.loads(buf.decode("utf-8") or "{}")
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


OLD_FRESH_S = 600.0


def old_reporting(st: Dict[str, Any], now: Optional[float] = None) -> bool:
    """0.3.6：舊的流量監看最近 10 分鐘有成功回報給 Hub 才讓給它。
    舊版沒在回報（不在實驗室網段的判斷錯了、連不到 Hub、太舊沒有這個欄位）→ 桌面版自己接手，不然這台就沒人監看。"""
    lr = st.get("last_report")
    if not isinstance(lr, dict) or not lr.get("ok"):
        return False
    try:
        t = float(lr.get("time") or 0)
    except (TypeError, ValueError):
        return False
    return (time.time() if now is None else now) - t < OLD_FRESH_S


# ---------------------------------------------------------------------------------------------- 網路
class NetMonitor:
    """內嵌的流量監看。start() 之後在背景跑；status() 給設定視窗看。"""

    def __init__(self, hubs: Callable[[], List[str]], data: Optional[Path] = None, port: int = NM_PORT,
                 old_port: int = OLD_PORT, sampler: Any = None, reporter: Any = None) -> None:
        self.hubs = hubs
        self.data = data or home() / "netmeter"
        self.port = port
        self.old_port = old_port
        self.sampler = sampler
        self.reporter = reporter
        self.agent: Any = None
        self.state = "starting"          # starting / running / old / busy / error / stopped
        self.detail = ""
        self.old_version = ""
        self.old_silent = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._main, name="qel-netmon", daemon=True)
            self._thread.start()

    def stop(self, wait: float = 3.0) -> None:
        self._stop.set()
        if self.agent is not None:
            self.agent.stop.set()
        if self._thread is not None:
            self._thread.join(wait)

    def set_hubs(self) -> None:
        if self.agent is not None:
            self.agent.cfg["hubs"] = self._hub_list()

    def _hub_list(self) -> List[str]:
        out = [str(h).rstrip("/") for h in (self.hubs() or []) if h]
        return list(dict.fromkeys(out))

    def _make_agent(self) -> Any:
        os.environ["QELNETMETER_HOME"] = str(self.data)
        self.data.mkdir(parents=True, exist_ok=True)
        _netmeter_path()
        from netmeter import agent as nm_agent
        from netmeter import config as nm_config

        class _Agent(nm_agent.Agent):
            def _update_loop(self) -> None:      # 桌面版自己更新；不用流量監看的自動更新
                return

            def check_update(self) -> None:
                return None

        cfg = nm_config.load()
        cfg.update(hubs=self._hub_list() or cfg["hubs"], control_port=self.port,
                   lan_hosts=False)              # 改 hosts 要系統管理員
        ag = _Agent(cfg=cfg, sampler=self.sampler, reporter=self.reporter)
        ag.info["version"] = version_tag()
        ag.info["agent"] = "qelapp"
        return ag

    def _setup_log(self) -> None:
        from logging.handlers import RotatingFileHandler

        lg = logging.getLogger("netmeter")
        if any(getattr(h, "_qel", False) for h in lg.handlers):
            return
        try:
            h = RotatingFileHandler(self.data / "netmeter.log", maxBytes=256 * 1024, backupCount=1, encoding="utf-8")
        except OSError:
            return
        h._qel = True                      # type: ignore[attr-defined]
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
        lg.propagate = False

    def _main(self) -> None:
        try:
            self.data.mkdir(parents=True, exist_ok=True)
            adopt_old_state(self.data)
            self._setup_log()
        except OSError as e:
            self.state, self.detail = "error", str(e)[:200]
            return
        while not self._stop.is_set():
            old = _ask(self.old_port) if self.old_port else None
            if old is not None and old_reporting(old):  # 舊的流量監看還在、而且有在回報：交給它
                self.state, self.old_version = "old", str(old.get("version") or "")
                self.detail = "舊的「QEL 流量監看」還在這台電腦執行，由它回報；解除安裝後桌面版自動接手"
                self._stop.wait(300)
                continue
            self.old_silent = old is not None           # 0.3.6：舊的在跑但沒在回報 → 桌面版接手
            if _ask(self.port) is not None:             # 這台另一個使用者的桌面版已經在監看
                self.state, self.detail = "busy", "這台電腦另一個使用者的桌面版正在監看"
                self._stop.wait(300)
                continue
            try:
                self.agent = self._make_agent()
                self.state, self.detail = "running", ""
                self.agent.run()                        # 停下來（stop）才回來
            except Exception as e:  # noqa: BLE001
                log.exception("背景監控")
                self.state, self.detail = "error", str(e)[:200]
            self.agent = None
            if self._stop.wait(60):
                break
        self.state = "stopped"

    def status(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"state": self.state, "detail": self.detail}
        if self.state == "old":
            out["old_version"] = self.old_version
        ag = self.agent
        if ag is not None:
            lr = dict(ag.last_report or {})
            out.update(id=ag.meter.id, on_net=bool(ag.meter.on_ifaces), last_report=lr, error=ag.last_error,
                       split=bool(getattr(ag.meter.flows, "ok", False)))
        return out

    def describe(self) -> str:
        s = self.status()
        if s["state"] == "running":
            lr = s.get("last_report") or {}
            if not s.get("on_net"):
                return "✔ 執行中（現在不在實驗室網段，只每 5 分鐘報到）"
            if lr.get("ok"):
                tail = "；舊的流量監看沒在回報，由桌面版接手，建議解除安裝它" if self.old_silent else ""
                return f"✔ 監看中（{int(max(0, time.time() - float(lr.get('time') or 0)) // 60)} 分鐘前回報{tail}）"
            return f"⚠ 回報失敗：{s.get('error') or '連不到 Hub'}" if lr else "✔ 執行中（還沒回報）"
        return {"starting": "啟動中…", "old": f"由舊的流量監看 {s.get('old_version', '')} 回報（建議解除安裝它）",
                "busy": "✔ 另一個使用者的桌面版在監看", "stopped": "已停止"}.get(s["state"], f"⚠ {s.get('detail')}")


# ---------------------------------------------------------------------------------------------- HFSS
def aedt_status() -> Dict[str, Any]:
    """這台電腦的 AEDT：{running, count, since}（psutil 找 ansysedt.exe）。"""
    try:
        import psutil
    except ImportError:
        return {"running": False, "count": 0, "since": None}
    procs = []
    for p in psutil.process_iter(["name", "create_time"]):
        try:
            if (p.info.get("name") or "").lower() in AEDT_NAMES:
                procs.append(p.info.get("create_time"))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {"running": bool(procs), "count": len(procs), "since": min((t for t in procs if t), default=None)}


def _version_key(path: str) -> int:
    m = re.search(r"[\\/]v(\d+)[\\/]", path)
    return int(m.group(1)) if m else 0


def find_lmutil() -> Optional[str]:
    """Ansys 內附的 lmutil.exe：環境變數 HFSS_LMUTIL → AWP_ROOTxxx → Program Files 裡最新版。"""
    p = os.environ.get("HFSS_LMUTIL")
    if p and os.path.isfile(p):
        return p
    cands: List[str] = []
    for k, v in os.environ.items():
        if re.fullmatch(r"(AWP_ROOT|ANSYSEM_ROOT|ANSYSLIC_DIR)\d*", k.upper()) and v:
            base = v.rstrip("\\/")
            cands += [os.path.join(base, "licensingclient", "winx64", "lmutil.exe"),
                      os.path.join(os.path.dirname(base), "licensingclient", "winx64", "lmutil.exe"),
                      os.path.join(base, "winx64", "lmutil.exe")]
    if sys.platform == "win32":
        for root in {os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files"}:
            cands += glob.glob(os.path.join(root, "ANSYS Inc", "v*", "licensingclient", "winx64", "lmutil.exe"))
            cands += glob.glob(os.path.join(root, "ANSYS Inc", "Shared Files", "Licensing", "winx64", "lmutil.exe"))
            cands += glob.glob(os.path.join(root, "ANSYS Inc", "ANSYS Student", "v*", "licensingclient", "winx64",
                                            "lmutil.exe"))
    found = [c for c in dict.fromkeys(cands) if os.path.isfile(c)]
    return max(found, key=_version_key) if found else None


def ansys_installed() -> bool:
    if any(re.fullmatch(r"(AWP_ROOT|ANSYSEM_ROOT)\d*", k.upper()) for k in os.environ):
        return True
    if sys.platform == "win32":
        for root in {os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files"}:
            if os.path.isdir(os.path.join(root, "ANSYS Inc")) or os.path.isdir(os.path.join(root, "AnsysEM")):
                return True
    return False


def run_lmstat(server: str, exe: Optional[str] = None, timeout: float = 30.0) -> Dict[str, str]:
    """依序試每個伺服器（; 分開），第一個有回應的就用。回傳 {text, server} 或 {error}。"""
    exe = exe or find_lmutil()
    if not exe:
        return {"error": "這台電腦找不到 lmutil.exe（Ansys 授權工具）"}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    last = ""
    for srv in [x.strip() for x in server.split(";") if x.strip()]:
        try:
            r = subprocess.run([exe, "lmstat", "-a", "-c", srv], capture_output=True, timeout=timeout,
                               creationflags=flags, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            last = f"{srv}：lmstat 超過 {timeout:.0f} 秒沒回應"
            continue
        except OSError as e:
            return {"error": f"執行 lmutil 失敗：{e}"}
        text = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        if "Users of " in text:
            return {"text": text, "server": srv}
        last = text or f"{srv}：沒有輸出"
    return {"text": last, "server": server}


def device_key() -> str:
    """這台電腦的回報憑證（0.3.12）：跟內嵌的流量監看用同一個檔案。"""
    _netmeter_path()
    from netmeter import config as nm_config

    return nm_config.device_key(home() / "netmeter")


def _post(url: str, body: Dict[str, Any], timeout: float, token: str = "") -> Dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": f"QELApp/{__version__}"})
    key = device_key()
    if key:
        req.add_header("X-QEL-Device-Key", key)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with _NO_PROXY.open(req, timeout=timeout) as r:
        raw = r.read()
    try:
        d = json.loads(raw or b"{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def identity() -> Dict[str, str]:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001
        user = os.environ.get("USERNAME", "")
    return {"host": socket.gethostname(), "user": user, "version": version_tag()}


class DeviceEnroll:
    """0.3.12：登入後用帳號告訴 Hub「這台的回報是我們的」（Hub 1.0.82 起；舊 Hub 沒有這個網址，之後再試）。

    who() → (Hub 位址清單, 登入 token)。每次登入送成功一次就好；失敗的話隔 every 秒再試。"""

    def __init__(self, who: Callable[[], Tuple[List[str], str]], every: float = 600.0) -> None:
        self.who, self.every = who, every
        self.done_for = ""
        self._next = 0.0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._main, name="qel-enroll", daemon=True)
            self._thread.start()

    def stop(self, wait: float = 1.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(wait)

    def once(self) -> bool:
        hubs, token = self.who()
        key = device_key()
        if not token or not key or token == self.done_for or time.time() < self._next:
            return False
        self._next = time.time() + self.every
        for h in hubs:
            try:
                _post(h.rstrip("/") + "/api/platform/device-key", {"key": key, "host": socket.gethostname()}, 8.0, token)
            except urllib.error.HTTPError:                # 舊 Hub（404）、登入過期、被站長停用：換下一輪再試
                return False
            except (OSError, ValueError):
                continue
            self.done_for, self._next = token, 0.0
            return True
        return False

    def _main(self) -> None:
        self._stop.wait(3)
        while not self._stop.is_set():
            try:
                self.once()
            except Exception:  # noqa: BLE001
                log.exception("登記回報憑證")
            self._stop.wait(20)


class HfssMonitor:
    """有 Ansys 的電腦：每 30 秒回報 AEDT 有沒有開；Hub 輪到這台時跑 lmstat。"""

    def __init__(self, hubs: Callable[[], List[str]], every: float = HFSS_EVERY,
                 present: Callable[[], bool] = None, status_fn: Callable[[], Dict[str, Any]] = None,
                 lmstat: Callable[[str], Dict[str, str]] = None) -> None:
        self.hubs = hubs
        self.every = every
        self.present = present or (lambda: ansys_installed() or find_lmutil() is not None)
        self.status_fn = status_fn or aedt_status
        self.lmstat = lmstat or run_lmstat
        self.hub = ""
        self.active = False
        self.last: Dict[str, Any] = {}
        self.lm_last: Dict[str, Any] = {}
        self._checked = 0.0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._main, name="qel-hfssmon", daemon=True)
            self._thread.start()

    def stop(self, wait: float = 2.0) -> None:
        self._stop.set()
        if self.active:
            try:
                self.once(closing=True, timeout=2.0)
            except Exception:  # noqa: BLE001
                pass
        if self._thread is not None:
            self._thread.join(wait)

    def payload(self, closing: bool = False) -> Dict[str, Any]:
        return dict(identity(), name="", aedt=self.status_fn(), task=None, closing=closing, source="qelapp")

    def once(self, closing: bool = False, timeout: float = 5.0) -> Optional[Dict[str, Any]]:
        """回報一次 → Hub 的回應（連不到 → None）。Hub 叫這台查 lmstat 就查。"""
        now = time.time()
        if not self.active and now - self._checked >= HFSS_RECHECK:
            self._checked = now
            try:
                self.active = bool(self.present())
            except Exception:  # noqa: BLE001
                self.active = False
        if not self.active:
            return None
        body = self.payload(closing)
        hubs = [self.hub] if self.hub else []
        hubs += [h for h in self.hubs() if h and h != self.hub]
        for h in hubs:
            try:
                resp = _post(h.rstrip("/") + "/api/hfss/usage", body, timeout)
            except Exception:  # noqa: BLE001
                continue
            self.hub = h
            self.last = {"time": now, "ok": True, "aedt": body["aedt"].get("running")}
            lm = resp.get("lmstat") or {}
            if not closing and lm.get("due") and lm.get("server"):
                res = self.lmstat(str(lm["server"]))
                try:
                    self.lm_last = _post(h.rstrip("/") + "/api/hfss/lmstat",
                                         {"host": body["host"], "user": body["user"], **res}, 10.0)
                except Exception as e:  # noqa: BLE001
                    self.lm_last = {"ok": False, "error": str(e)}
            return resp
        self.last = {"time": now, "ok": False}
        return None

    def _main(self) -> None:
        self._stop.wait(5)
        while not self._stop.is_set():
            try:
                self.once()
            except Exception:  # noqa: BLE001
                log.exception("HFSS 回報")
            self._stop.wait(self.every)

    def describe(self) -> str:
        if not self.active:
            return "這台沒有 Ansys（不回報）"
        if not self.last:
            return "啟動中…"
        if not self.last.get("ok"):
            return "⚠ 連不到 Hub"
        return "✔ 回報中（AEDT " + ("開著" if self.last.get("aedt") else "沒開") + "）"


# ---------------------------------------------------------------------------------------------- 授權伺服器
LM_EVERY = 15.0
LM_BACKLOG = 512 * 1024             # 第一次讀檔尾端這麼多（之前的紀錄）
LM_LINE = re.compile(r"^\s*(?P<h>\d{1,2}):(?P<m>\d\d):(?P<s>\d\d)\s+\((?P<daemon>[^)]+)\)\s+"
                     r"(?P<kind>OUT|IN|DENIED|QUEUED|UNSUPPORTED):\s+\"(?P<feature>[^\"]+)\"\s+"
                     r"(?P<user>[^@\s]+)@(?P<host>\S+)(?P<rest>.*)$")
LM_TS = re.compile(r"TIMESTAMP\s+(?P<mo>\d{1,2})/(?P<d>\d{1,2})/(?P<y>\d{4})")
LM_RESTART = re.compile(r"\(lmgrd\).*(?:FlexNet Licensing.*started|Started ansyslmd|Done rereading)", re.I)
LM_COUNT = re.compile(r"\((\d+)\s+licenses?\)")
SERVER_PROCS = ("lmgrd.exe", "ansyslmd.exe", "lmgrd", "ansyslmd")


def lm_log_candidates() -> List[str]:
    """Ansys License Manager 的紀錄檔：環境變數 QEL_LMLOG → 預設位置。"""
    out = [os.environ.get("QEL_LMLOG", "")]
    for root in {os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files"}:
        base = os.path.join(root, "ANSYS Inc", "Shared Files", "Licensing")
        out += [os.path.join(base, n) for n in ("license.log", "ansyslmd.log", "lmgrd.log")]
        out += glob.glob(os.path.join(base, "*.log"))
    return [p for p in dict.fromkeys(out) if p and os.path.isfile(p)]


def is_license_server() -> bool:
    try:
        import psutil
    except ImportError:
        return False
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() in SERVER_PROCS:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


class LmLogParser:
    """FlexNet 紀錄檔的行 → 事件 {t, kind, feature, user, host, count, msg}。行裡只有時間：日期看 TIMESTAMP 行，
    沒有就用今天；時間往回跳（過午夜）→ 日期加一天。"""

    def __init__(self, today: Optional[time.struct_time] = None) -> None:
        lt = today or time.localtime()
        self.date = (lt.tm_year, lt.tm_mon, lt.tm_mday)
        self.last_sec = -1

    def _epoch(self, h: int, m: int, s: int) -> float:
        sec = h * 3600 + m * 60 + s
        if self.last_sec >= 0 and sec + 3600 < self.last_sec:          # 過了午夜
            y, mo, d = self.date
            t = time.mktime((y, mo, d, 12, 0, 0, 0, 0, -1)) + 86400
            lt = time.localtime(t)
            self.date = (lt.tm_year, lt.tm_mon, lt.tm_mday)
        self.last_sec = sec
        y, mo, d = self.date
        return time.mktime((y, mo, d, h, m, s, 0, 0, -1))

    def feed(self, text: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for line in text.splitlines():
            ts = LM_TS.search(line)
            if ts:
                self.date = (int(ts.group("y")), int(ts.group("mo")), int(ts.group("d")))
                self.last_sec = -1
                continue
            m = LM_LINE.match(line)
            if m:
                cm = LM_COUNT.search(m.group("rest") or "")
                rest = (m.group("rest") or "").strip()
                out.append({"t": self._epoch(int(m.group("h")), int(m.group("m")), int(m.group("s"))),
                            "kind": m.group("kind"), "feature": m.group("feature"), "user": m.group("user"),
                            "host": m.group("host"), "count": int(cm.group(1)) if cm else 1,
                            "msg": rest.strip("() ")[:160] if m.group("kind") != "OUT" and m.group("kind") != "IN" else ""})
                continue
            if LM_RESTART.search(line):
                hm = re.match(r"^\s*(\d{1,2}):(\d\d):(\d\d)", line)
                t = self._epoch(*map(int, hm.groups())) if hm else time.time()
                out.append({"t": t, "kind": "RESTART", "feature": "", "user": "", "host": "", "count": 1,
                            "msg": "授權伺服器啟動 / 重新讀設定"})
        return out


class LmLogWatcher:
    """授權伺服器那台：每 15 秒把紀錄檔新增的行（解析成事件）送到 Hub /api/hfss/lmlog。不是授權伺服器就不做事。"""

    def __init__(self, hubs: Callable[[], List[str]], every: float = LM_EVERY,
                 find: Callable[[], List[str]] = None, server: Callable[[], bool] = None) -> None:
        self.hubs = hubs
        self.every = every
        self.find = find or lm_log_candidates
        self.server = server or is_license_server
        self.path = ""
        self.pos = -1
        self.parser = LmLogParser()
        self.pending: List[Dict[str, Any]] = []
        self.last: Dict[str, Any] = {}
        self._checked = 0.0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._main, name="qel-lmlog", daemon=True)
            self._thread.start()

    def stop(self, wait: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(wait)

    def _locate(self) -> None:
        now = time.time()
        if self.path or now - self._checked < HFSS_RECHECK:
            return
        self._checked = now
        cands = self.find()
        if not cands:
            return
        if not self.server() and not os.environ.get("QEL_LMLOG"):
            return
        # 有 ansyslmd 的那個（最近改過的優先）
        def score(p: str) -> tuple:
            try:
                with open(p, "rb") as f:
                    f.seek(max(0, os.path.getsize(p) - 65536))
                    data = f.read()
                has = b"ansyslmd" in data or b"lmgrd" in data
            except OSError:
                has = False
            return (has, os.path.getmtime(p))
        self.path = max(cands, key=score)

    def read_new(self) -> List[Dict[str, Any]]:
        try:
            size = os.path.getsize(self.path)
        except OSError:
            self.path = ""
            return []
        if self.pos < 0 or size < self.pos:                 # 第一次 / 紀錄檔換新了
            self.pos = max(0, size - LM_BACKLOG) if self.pos < 0 else 0
            self.parser = LmLogParser()
        if size == self.pos:
            return []
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = f.read(min(size - self.pos, 4 * 1024 * 1024))
        cut = data.rfind(b"\n")
        if cut < 0:
            return []
        self.pos += cut + 1
        return self.parser.feed(data[:cut + 1].decode("utf-8", "replace"))

    def once(self) -> Optional[int]:
        self._locate()
        if not self.path:
            return None
        self.pending += self.read_new()
        self.pending = self.pending[-2000:]
        body = {"host": socket.gethostname(), "version": version_tag(), "file": self.path, "events": self.pending[:500]}
        for h in [x for x in self.hubs() if x]:
            try:
                r = _post(h.rstrip("/") + "/api/hfss/lmlog", body, 10.0)
            except Exception:  # noqa: BLE001
                continue
            self.pending = self.pending[500:]
            self.last = {"time": time.time(), "ok": True, "added": r.get("added", 0)}
            return int(r.get("added") or 0)
        self.last = {"time": time.time(), "ok": False}
        return None

    def _main(self) -> None:
        self._stop.wait(8)
        while not self._stop.is_set():
            try:
                self.once()
            except Exception:  # noqa: BLE001
                log.exception("授權伺服器紀錄")
            self._stop.wait(self.every)

    def describe(self) -> str:
        if not self.path:
            return ""
        if not self.last:
            return "授權伺服器紀錄：啟動中…"
        return ("授權伺服器紀錄：✔ 回報中" if self.last.get("ok") else "授權伺服器紀錄：⚠ 連不到 Hub") + f"（{self.path}）"
