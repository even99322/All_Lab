"""量完自動用讀檔程式（LabLogViewer）開啟新數據（0.0.31）。

* LabLogViewer 開著（1.0.0 正式版；開發版 2.1.6 以上）→ 透過本機連線 qel-lablogviewer-<使用者> 送 {"cmd": "open", "path": …}；
* 沒開 → 啟動它並開這個檔：它上次開啟時記在 ~/.qel/lablogviewer/app.json 的程式，否則一般的安裝位置
  （Windows：%LOCALAPPDATA%\\Programs\\LabLogViewer\\LabLogViewer.exe；macOS：/Applications/LabLogViewer.app）。
* settings.yaml lablogviewer.open_after_measure: false 可以關掉；分檔量測（雙層分檔，一個外圈值一個檔）不開。
* 寵物經驗值：訊息附上這次量測的資訊（measurement_info）。開檔時一起送；不開檔時（關掉自動開啟、分檔）改送
  {"cmd": "exp", …}（只記經驗，不開視窗）。讀檔程式沒開 → 以 --pet-exp '<json>' 啟動（沒有要開的檔時記完就結束）。
  遠端量測：發起的電腦 80%、量測的電腦 20%；本機 100%。settings.yaml lablogviewer.pet_exp: false 可以關掉。
"""
from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from ..settings import setting


def server_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001
        user = "user"
    return "qel-lablogviewer-" + "".join(c for c in user if c.isalnum() or c in "-_")[:40]


def send(message: dict, timeout_ms: int = 1500) -> bool:
    try:
        from PyQt6 import QtNetwork
    except ImportError:
        return False
    sock = QtNetwork.QLocalSocket()
    sock.connectToServer(server_name())
    if not sock.waitForConnected(timeout_ms):
        return False
    sock.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(timeout_ms)
    ok = sock.waitForReadyRead(timeout_ms) and b'"ok"' in bytes(sock.readAll())
    sock.disconnectFromServer()
    return ok


def find_command() -> Optional[List[str]]:
    env = os.environ.get("LABLOGVIEWER_EXE")
    if env and Path(env).exists():
        return [env]
    try:
        info = json.loads((Path.home() / ".qel" / "lablogviewer" / "app.json").read_text(encoding="utf-8"))
        exe = str(info.get("exe") or "")
        if exe and Path(exe).exists():
            return [exe, *[str(a) for a in info.get("args") or []]]
    except (OSError, ValueError):
        pass
    if sys.platform == "win32":
        p = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Programs" / "LabLogViewer" \
            / "LabLogViewer.exe"
        if p.is_file():
            return [str(p)]
    if sys.platform == "darwin":
        for app in (Path("/Applications/LabLogViewer.app"), Path.home() / "Applications" / "LabLogViewer.app"):
            if app.is_dir():
                return ["open", "-a", str(app), "--args"]
    return None


def pick(paths: Sequence[Path]) -> Optional[Path]:
    """存了幾種格式時開哪一個：.nc 優先，再原生 HDF5。"""
    ps = [Path(p) for p in paths if Path(p).is_file()]
    for suf in (".nc", ".h5", ".hdf5"):
        for p in ps:
            if p.name.lower().endswith(suf) and not p.name.lower().endswith(".lm.h5"):
                return p
    return ps[0] if ps else None


SHARE_LOCAL, SHARE_INITIATOR, SHARE_MEASURER = 1.0, 0.8, 0.2


def pet_exp_enabled() -> bool:
    return bool(setting("lablogviewer.pet_exp", True))


def measurement_info(dataset, share: float = SHARE_LOCAL, paths: Sequence[Path] = (),
                     run_id: Optional[str] = None) -> Optional[dict]:
    """這次量測給寵物經驗值用的資訊：run_id、量測分鐘（扣掉暫停）、完成比例、分配比例。沒有 run_id → None。"""
    md = getattr(dataset, "metadata", None) or {}
    run_id = str(run_id or md.get("run_id") or "")
    if not run_id:
        return None
    times = sorted(float(r.timestamp) for r in getattr(dataset, "records", []) if getattr(r, "timestamp", None))
    span = 0.0
    if len(times) >= 2:
        span = times[-1] - times[0]
        span += span / (len(times) - 1)                      # 第一點本身也花了大約一點的時間
    minutes = max(0.0, span - float(md.get("paused_seconds") or 0.0)) / 60.0
    planned = max(1, int(getattr(dataset, "planned_points", 0) or len(times) or 1))
    fraction = min(1.0, len(times) / planned)
    return {"run_id": run_id, "minutes": round(minutes, 3), "fraction": round(fraction, 4), "share": float(share),
            "paths": [str(Path(p).resolve()) for p in paths]}


def _launch(args: List[str]) -> str:
    cmd = find_command()
    if cmd is None:
        return "missing"
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200
    else:
        kw["start_new_session"] = True
    subprocess.Popen([*cmd, *args], **kw)
    return "started"


def open_file(path: Path, info: Optional[dict] = None) -> str:
    """→ "sent"（交給開著的讀檔程式）/ "started"（啟動讀檔程式）/ "missing"（找不到讀檔程式）。
    info（measurement_info）：寵物經驗值，跟著開檔一起送。"""
    path = Path(path).resolve()
    msg: dict = {"cmd": "open", "path": str(path)}
    if info and pet_exp_enabled():
        msg["measurement"] = info
    if send(msg):
        return "sent"
    args = [str(path)]
    if "measurement" in msg:
        args += ["--pet-exp", json.dumps(info, ensure_ascii=False)]
    return _launch(args)


def notify_exp(info: Optional[dict]) -> Optional[str]:
    """只記寵物經驗值、不開視窗（關掉自動開啟、分檔、遠端量測的另一端）。"""
    if not info or not pet_exp_enabled():
        return None
    if send({"cmd": "exp", "measurement": info}):
        return "sent"
    return _launch(["--pet-exp", json.dumps(info, ensure_ascii=False)])


# ---- 1.0.36：背景執行緒要送經驗值 → 交給主執行緒 ----------------------------------------------
# QLocalSocket 是 Qt 物件，只能在有 Qt 事件迴圈的執行緒用。量測節點在背景執行緒（Python thread）存檔後送經驗值，
# 在那裡建立 QLocalSocket 會讓主執行緒之後處理到它留下的事件時當機（實測：遠端量測結束後約一半機率閃退）。
# 有視窗的程式在主執行緒呼叫 use_gui_thread()；之後 notify_exp_any_thread() 從背景執行緒呼叫時改由主執行緒送。
# 沒有視窗的節點（python -m labcontrol node）沒有 Qt 事件迴圈與事件過濾器，照原本直接送。
_gui_dispatch = None


def use_gui_thread() -> None:
    """在主執行緒（建立主視窗時）呼叫一次。"""
    global _gui_dispatch
    if _gui_dispatch is not None:
        return
    from PyQt6 import QtCore

    class _Dispatch(QtCore.QObject):
        run = QtCore.pyqtSignal(object)

    d = _Dispatch()
    d.run.connect(lambda fn: fn(), QtCore.Qt.ConnectionType.QueuedConnection)
    _gui_dispatch = d


def notify_exp_any_thread(info: Optional[dict]) -> Optional[str]:
    """notify_exp，但可以從任何執行緒呼叫：不在主執行緒時排到主執行緒送（不等結果）。"""
    import threading

    if _gui_dispatch is not None and threading.current_thread() is not threading.main_thread():
        if not info or not pet_exp_enabled():
            return None
        _gui_dispatch.run.emit(lambda: notify_exp(info))
        return "queued"
    return notify_exp(info)


def enabled() -> bool:
    return bool(setting("lablogviewer.open_after_measure", True))


def after_measure(paths: Sequence[Path], split: bool, info: Optional[dict] = None) -> Optional[str]:
    """量完存好檔之後呼叫：分檔量測或關掉時不開（但寵物經驗值照記）。回傳 open_file 的結果或 None。"""
    p = pick(paths)
    if split or not enabled() or p is None:
        notify_exp(info)
        return None
    return open_file(p, info)
