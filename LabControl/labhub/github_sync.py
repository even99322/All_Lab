"""1.0.13：控制台「從 GitHub 取得新版」——Hub（NAS）自己到 GitHub Releases 下載雲端打包好的檔案，不用站長先下載再上傳。

    GET  /api/platform/console/github           → 最新的 labcontrol-v* 與 lablogviewer-v* 發佈，每個檔案：判斷為哪個模塊、
                                                   線上是不是已經有了；以及下載工作的進度、自動模式
    POST /api/platform/console/github/fetch      {publish: bool} → 下載線上還沒有的檔案到暫存（跟上傳的一樣列在「發佈更新」），
                                                   publish = true 時下載完直接發佈（Hub 最後才更新）
    PUT  /api/platform/console/github/auto       {auto: bool} → 每 30 分鐘檢查一次，有新版自動下載並發佈
                                                   （1.0.51：Hub、論文庫只下載到暫存，不自動發佈）

GitHub repo 是公開的，不需要 token（每小時 60 次 API 查詢；結果快取 60 秒）。``LABHUB_GITHUB_TOKEN`` 可以給 token，
``LABHUB_GITHUB_REPO`` / ``LABHUB_GITHUB_API`` 改 repo / API 位址（測試用）。只用標準函式庫。
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .packages import PackageError, binary_prefixes, identify_binary

log = logging.getLogger(__name__)

PREFIXES = ("labcontrol-v", "hub-v", "lablogviewer-v", "hfss-v", "netmeter-v",   # 1.0.17 模擬；1.0.30 流量監看；1.0.36 Hub
            "qelapp-v",                                                           # 1.0.54：量子工程平台桌面版
            "qelweb-v")                                                           # 1.0.67：實驗室網站
CACHE_S = 60.0
AUTO_EVERY_S = 30 * 60.0
DAILY_LIMIT = 8 * 1024 ** 3            # 1.0.62：一天最多從 GitHub 下載 8 GB（全部程式一套約 1.5 GB）
PER_FILE_DAY = 2                         # 1.0.62：同一個檔 24 小時內最多下載 2 次（Hub 一直重開也不會一直重抓）
RETRY_FAILED_S = 24 * 3600.0          # 1.0.32：自動模式下載 / 暫存失敗的檔，24 小時內不再自動重抓（避免每 30 分鐘重下載同一個大檔）
_ZIP = re.compile(r"^(?P<name>LabControlHub|LabControlMonitor|LabControl|LabLogViewerPets|LabLogViewer|paperlib)"
                  r"[_-]v?(?P<ver>\d+(?:\.\d+){0,3})(?P<upd>[_-]update)?\.zip$", re.I)
_REG_ZIP = re.compile(r"^(?P<name>[A-Za-z]+)[_-]v?(?P<ver>\d+(?:\.\d+){0,3})\.zip$", re.I)   # 1.0.50 登記的程式
_ZIP_TARGET = {"labcontrolhub": "hub", "labcontrolmonitor": "monitor", "labcontrol": "labcontrol",
               "lablogviewerpets": "llvpets", "lablogviewer": "lablogviewer",
               "paperlib": "paperlib"}


class GithubError(RuntimeError):
    pass


def _vkey(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def guess(name: str) -> Optional[Dict[str, Any]]:
    """從檔名猜是哪個模塊、哪一版（下載前用來判斷線上有沒有）；認不出來 → None。"""
    m = _ZIP.match(name)
    if m:
        tid = _ZIP_TARGET.get(m.group("name").lower())
        if tid:
            return {"target": tid, "version": m.group("ver"), "file": name, "partial": bool(m.group("upd"))}
    m = _REG_ZIP.match(name)
    if m and m.group("name").lower() in binary_prefixes():
        return {"target": binary_prefixes()[m.group("name").lower()], "version": m.group("ver"), "file": name}
    try:
        b = identify_binary(name)
    except PackageError:
        return None
    return {"target": b["target"], "version": b["version"], "file": name, "platform": b["platform"]} if b else None


class GithubSync:
    def __init__(self, console: Any) -> None:
        self.console = console
        self.repo = os.environ.get("LABHUB_GITHUB_REPO", "even99322/All_Lab")
        self.api = os.environ.get("LABHUB_GITHUB_API", "https://api.github.com").rstrip("/")
        self.token = os.environ.get("LABHUB_GITHUB_TOKEN", "")
        self.lock = threading.Lock()
        self._cache: Optional[tuple] = None
        self.job: Optional[Dict[str, Any]] = None
        self.cfg_path = Path(console.dir).parent / "github_sync.json"
        self.on_bytes: Optional[Callable[[int, int], None]] = None      # 1.0.32：下載了多少（網路用量頁的「Hub 從 GitHub 下載」）
        self._auto_thread: Optional[threading.Thread] = None
        if self.config().get("auto"):
            self._start_auto()

    # ---- 設定 ---------------------------------------------------------------------------------
    def config(self) -> Dict[str, Any]:
        try:
            return json.loads(self.cfg_path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            return {}

    def _save_cfg(self, **kw: Any) -> None:
        d = self.config()
        d.update(kw)
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def set_auto(self, on: bool, by: str = "") -> Dict[str, Any]:
        self._save_cfg(auto=bool(on), auto_by=by)
        if on:
            self._start_auto()
        return self.config()

    # ---- GitHub ------------------------------------------------------------------------------
    def _open(self, url: str, timeout: float = 20.0, accept: str = "application/vnd.github+json"):
        req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "QEL-Hub"})
        if self.token and url.startswith(self.api):
            req.add_header("Authorization", f"Bearer {self.token}")
        return urllib.request.urlopen(req, timeout=timeout)

    def _releases_raw(self, force: bool = False) -> List[Dict[str, Any]]:
        if not force and self._cache and time.time() - self._cache[0] < CACHE_S:
            return self._cache[1]
        try:
            with self._open(f"{self.api}/repos/{self.repo}/releases?per_page=100") as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise GithubError(f"GitHub 回應 {e.code}（{e.reason}）") from None
        except (urllib.error.URLError, OSError) as e:
            raise GithubError(f"連不到 GitHub：{getattr(e, 'reason', e)}（NAS 要能上網）") from None
        if not isinstance(data, list):
            raise GithubError("GitHub 回傳的格式不對")
        self._cache = (time.time(), data)
        return data

    def latest(self, force: bool = False) -> List[Dict[str, Any]]:
        """每個程式最新的一版（labcontrol-v*、lablogviewer-v*），每個檔案標出線上有沒有。"""
        out = []
        raw = [r for r in self._releases_raw(force) if not r.get("draft") and not r.get("prerelease")]
        staged = {(it.get("file"), it.get("version")) for it in self.console.items() if not it.get("done")}
        extra = []
        try:                                     # 1.0.50：「發佈程式」頁登記的 GitHub 標籤前綴
            extra = self.console.hub.platform.github_prefixes()
        except Exception:  # noqa: BLE001
            pass
        picked = []
        for prefix in tuple(PREFIXES) + tuple(p for p in extra if p not in PREFIXES):
            rels = [r for r in raw if str(r.get("tag_name", "")).startswith(prefix)]
            if rels:
                rel = max(rels, key=lambda r: _vkey(r["tag_name"][len(prefix):]))
                picked.append((rel, [(a, g) for a in rel.get("assets") or [] for g in [guess(a.get("name", ""))] if g]))
        # 1.0.59：一次比對全部檔案（以前每個檔各掃一次 NAS 上所有程式的所有版本，檔案一多頁面和按鈕都要等好幾秒）
        decorated = iter(self.console.decorate([dict(g) for _, ag in picked for _, g in ag]))
        for rel, ag in picked:
            files = []
            for a, g in ag:
                item = next(decorated)
                files.append({"name": a["name"], "size": a.get("size", 0), "url": a.get("browser_download_url", ""),
                              "target": g["target"], "version": g["version"], "platform": g.get("platform"),
                              "online": bool(item.get("online")), "older": bool(item.get("older")),
                              "current": item.get("current"), "staged": (a["name"], g["version"]) in staged,
                              "body": str(rel.get("body") or "").strip()[:4000]})
            out.append({"tag": rel["tag_name"], "name": rel.get("name") or rel["tag_name"],
                        "date": rel.get("published_at"), "url": rel.get("html_url"), "files": files})
        return out

    def wanted(self, releases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """要下載的：線上還沒有、不是比線上舊、還沒在暫存裡的。"""
        return [f for r in releases for f in r["files"] if not f["online"] and not f["older"] and not f["staged"]]

    def view(self, force: bool = False) -> Dict[str, Any]:
        cfg = self.config()
        res: Dict[str, Any] = {"repo": self.repo, "auto": bool(cfg.get("auto")), "last_auto": cfg.get("last_auto"),
                               "last_auto_result": cfg.get("last_auto_result"), "job": self.job_view()}
        try:
            rel = self.latest(force)
            res.update(ok=True, releases=rel, wanted=[f["name"] for f in self.wanted(rel)])
        except GithubError as e:
            res.update(ok=True, error=str(e), releases=[], wanted=[])
        return res

    # ---- 下載 --------------------------------------------------------------------------------
    def job_view(self) -> Optional[Dict[str, Any]]:
        with self.lock:
            return json.loads(json.dumps(self.job)) if self.job else None

    def fetch(self, by: str, publish: bool = False, names: Optional[List[str]] = None,
              wait: bool = False, auto: bool = False) -> Dict[str, Any]:
        # 1.0.57：「檢查有沒有在跑」和「開始」要一起做：以前查 GitHub 那幾秒之間，自動模式和站長按的「取得新版」
        # 會同時開跑兩個下載，寫同一個 .part 檔 → 先下完的把它改名走，另一個就「No such file or directory」
        with self.lock:
            if self.job and not self.job.get("done"):
                return json.loads(json.dumps(self.job))
            starting = {"id": "starting", "by": by, "done": False, "files": [], "started": time.time(),
                        "message": "查 GitHub 上的新版…"}
            self.job = starting
        if wait:
            return self._prepare(starting, by, publish, names, auto, raise_errors=True)
        # 1.0.59：按鈕馬上回應——查 GitHub、比對線上版本都在背景做（以前要等這些做完才回應，按下去好幾秒沒反應）
        threading.Thread(target=self._prepare, args=(starting, by, publish, names, auto), name="github-fetch",
                         daemon=True).start()
        return self.job_view() or starting

    def _prepare(self, starting: Dict[str, Any], by: str, publish: bool, names: Optional[List[str]], auto: bool,
                 raise_errors: bool = False) -> Dict[str, Any]:
        try:
            files = self.wanted(self.latest(force=True))
        except Exception as e:  # noqa: BLE001
            with self.lock:
                if raise_errors:
                    self.job = None
                else:
                    self.job = dict(starting, done=True, finished=time.time(), message=f"❌ {e}")
            if raise_errors:
                raise
            return self.job_view() or {}
        if names:
            files = [f for f in files if f["name"] in names]
        if auto:
            failed = self.config().get("failed") or {}
            files = [f for f in files if time.time() - float(failed.get(f["name"], 0)) > RETRY_FAILED_S]
        job = {"id": secrets.token_hex(4), "by": by, "publish": bool(publish), "auto": bool(auto), "started": time.time(),
               "done": not files, "files": [{"name": f["name"], "size": f["size"], "got": 0, "status": "等待",
                                            "item": None} for f in files], "message": "" if files else "線上都是最新版"}
        with self.lock:
            self.job = job
        if files:
            self._run(job, files)                          # 已經在背景執行緒（或 wait=True 的呼叫者）裡
        return self.job_view() or job

    def _budget(self, f: Dict[str, Any]) -> str:
        """1.0.62：不要因為程式錯誤一直從 GitHub 下載（實驗室對外每天有 100 GB 上限）。
        先把這次的下載記到 github_sync.json（Hub 下載到一半被砍掉也留著紀錄），超過次數 / 每日上限 → 回原因。"""
        now = time.time()
        cfg = self.config()
        log_ = {k: [t for t in v if now - float(t) < 86400] for k, v in (cfg.get("downloads") or {}).items()
                if isinstance(v, list)}
        log_ = {k: v for k, v in log_.items() if v}
        times = log_.get(f["name"], [])
        if len(times) >= PER_FILE_DAY:
            return f"24 小時內已經下載 {len(times)} 次，先不再抓（明天再試，或檢查為什麼沒有發佈成功）"
        sizes = cfg.get("download_bytes") or {}
        day = time.strftime("%Y-%m-%d")
        used = int(sizes.get(day) or 0)
        if used + int(f.get("size") or 0) > DAILY_LIMIT:
            return f"今天從 GitHub 已經下載 {used / 1024 ** 3:.1f} GB，超過每日上限 {DAILY_LIMIT / 1024 ** 3:.0f} GB"
        log_.setdefault(f["name"], []).append(now)
        self._save_cfg(downloads=log_, download_bytes={day: used + int(f.get("size") or 0)})
        return ""

    def _set(self, job: Dict[str, Any], i: int, **kw: Any) -> None:
        with self.lock:
            job["files"][i].update(kw)

    def _download(self, url: str, dst: Path, progress: Callable[[int], None]) -> None:
        tmp = dst.with_name(f"{dst.name}.{os.getpid()}.{threading.get_ident()}.part")   # 1.0.57：每個下載自己的暫存檔
        try:
            with self._open(url, timeout=60, accept="application/octet-stream") as r, open(tmp, "wb") as f:
                got = 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    progress(got)
                    if self.on_bytes is not None:
                        try:
                            self.on_bytes(len(chunk), 0)
                        except Exception:  # noqa: BLE001
                            pass
            os.replace(tmp, dst)
        finally:
            try:
                tmp.unlink()                    # 下載失敗留下的暫存檔
            except OSError:
                pass

    def _run(self, job: Dict[str, Any], files: List[Dict[str, Any]]) -> None:
        tmpdir = Path(self.console.dir) / "_github"
        tmpdir.mkdir(parents=True, exist_ok=True)
        for old in tmpdir.glob("*.part"):                 # 1.0.57：以前中斷留下的暫存檔（一天以上）
            try:
                if time.time() - old.stat().st_mtime > 86400:
                    old.unlink()
            except OSError:
                pass
        staged: List[Dict[str, Any]] = []
        for i, f in enumerate(files):
            why = self._budget(f)
            if why:
                self._set(job, i, status=f"❌ {why}")
                continue
            self._set(job, i, status="下載中")
            dst = tmpdir / f["name"]
            self._save_cfg(inflight={"name": f["name"], "t": time.time()})   # 1.0.55：處理到一半 Hub 被砍掉 → 下次跳過
            try:
                self._download(f["url"], dst, lambda got, i=i: self._set(job, i, got=got))
                if f["size"] and dst.stat().st_size != f["size"]:
                    raise GithubError(f"下載不完整（{dst.stat().st_size:,} / {f['size']:,} bytes）")
                kw = {"notes": f["body"]} if f.get("body") else {}       # 1.0.50：Release 說明當更新說明
                it = self.console.stage_path(dst, f["name"], f"{job['by']}（GitHub）", **kw)
                staged.append(it)
                self._set(job, i, status="已下載", item=it["id"], got=f["size"])
            except Exception as e:  # noqa: BLE001 - 一個檔失敗不影響其他的
                self._set(job, i, status=f"❌ {e}")
                failed = dict(self.config().get("failed") or {})
                failed[f["name"]] = time.time()
                self._save_cfg(failed={k: v for k, v in failed.items() if time.time() - v < 7 * 86400})
                try:
                    dst.unlink()
                except OSError:
                    pass
        self._save_cfg(inflight=None)
        if job["publish"]:
            # Hub 最後才更新（它會重新啟動）
            for it in sorted(staged, key=lambda x: x.get("target") == "hub"):
                idx = next(k for k, x in enumerate(job["files"]) if x.get("item") == it["id"])
                if job.get("auto") and it.get("kind") == "web":
                    # 1.0.51：repo 有其他協作者時，GitHub 上的 Hub / 論文庫更新不自動套用，等站長在控制台按發佈
                    self._set(job, idx, status="已下載：Hub / 論文庫要站長在「發佈更新」按發佈")
                    continue
                self._set(job, idx, status="發佈中")
                try:
                    r = self.console.publish(it["id"], f"{job['by']}（GitHub）")
                    self._set(job, idx, status="更新中（控制代理）" if r.get("job") else "✔ 已發佈")
                except Exception as e:  # noqa: BLE001
                    self._set(job, idx, status=f"❌ 發佈失敗：{e}")
        with self.lock:
            job["done"] = True
            job["finished"] = time.time()
            ok = sum(1 for x in job["files"] if not str(x["status"]).startswith("❌"))
            job["message"] = f"{ok} / {len(job['files'])} 個檔案完成"

    # ---- 自動 --------------------------------------------------------------------------------
    def _start_auto(self) -> None:
        if self._auto_thread is not None and self._auto_thread.is_alive():
            return
        self._auto_thread = threading.Thread(target=self._auto_loop, name="github-auto", daemon=True)
        self._auto_thread.start()

    def auto_once(self) -> Dict[str, Any]:
        try:
            job = self.fetch(self.config().get("auto_by") or "自動", publish=True, wait=True, auto=True)
            result = job.get("message") or ""
        except GithubError as e:
            result = f"❌ {e}"
        self._save_cfg(last_auto=time.time(), last_auto_result=result)
        return {"result": result}

    def _skip_crashed(self) -> None:
        """1.0.55：上次下載 / 處理某個檔案時 Hub 整個不見了（記憶體不夠被系統砍掉、NAS 重開）：把那個檔當成失敗，
        自動模式 RETRY_FAILED_S 內不再試，免得每次重開 60 秒又抓同一個檔、又被砍、一直重開。"""
        inf = self.config().get("inflight")
        if not isinstance(inf, dict) or not inf.get("name"):
            return
        failed = dict(self.config().get("failed") or {})
        failed[str(inf["name"])] = time.time()
        self._save_cfg(inflight=None, failed=failed,
                       last_auto_result=f"❌ 上次處理 {inf['name']} 時 Hub 中斷了，自動模式先跳過這個檔（可以在控制台手動取得）")
        log.warning("GitHub 自動取得：上次處理 %s 時 Hub 中斷，先跳過", inf["name"])

    def _auto_loop(self) -> None:
        self._skip_crashed()
        time.sleep(60)
        while self.config().get("auto"):
            self.auto_once()
            for _ in range(int(AUTO_EVERY_S / 5)):
                if not self.config().get("auto"):
                    return
                time.sleep(5)
