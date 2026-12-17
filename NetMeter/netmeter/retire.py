"""1.0.13：這台電腦裝了量子工程平台桌面版 → 單獨的「QEL 流量監看」自己移除，改由桌面版監看。

桌面版（0.3.0 起）內建同一個監看程式，但看到舊的流量監看還在執行時會讓給它（不重複回報），
所以 Hub 的設備表一直顯示舊版（v1.0.12）。這一版透過自動更新裝上後：
* 每 10 分鐘看一次這台有沒有桌面版（C:\\Users\\*\\AppData\\Local\\Programs\\QELApp\\QELApp.exe，
  或環境變數 QEL_QELAPP_EXE 指的檔）；
* 有 → 刪掉系統排程「QEL\\NetMeter」、登入啟動，安靜執行解除安裝程式，然後結束；桌面版 5 分鐘內接手。
* 這台是 Hub 指定的「代讀電腦」（代讀別間實驗室的路由器）→ 不移除：代讀要開機就在、不用登入。
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, List, Optional

log = logging.getLogger("netmeter")
CHECK_S = 600.0


def _user_dirs() -> Iterable[Path]:
    root = Path(os.environ.get("SystemDrive", "C:") + "\\") / "Users"
    try:
        return [p for p in root.iterdir() if p.is_dir()]
    except OSError:
        return []


def qelapp_exe(user_dirs: Optional[Iterable[Path]] = None) -> Optional[Path]:
    """這台電腦（任何一個使用者）裝了桌面版 → 它的 QELApp.exe；沒有 → None。"""
    env = os.environ.get("QEL_QELAPP_EXE", "")
    if env:
        return Path(env) if Path(env).is_file() else None
    cands: List[Path] = []
    la = os.environ.get("LOCALAPPDATA", "")
    if la:
        cands.append(Path(la) / "Programs" / "QELApp" / "QELApp.exe")
    for u in (user_dirs if user_dirs is not None else _user_dirs()):
        cands.append(Path(u) / "AppData" / "Local" / "Programs" / "QELApp" / "QELApp.exe")
    for p in cands:
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def uninstaller(exe: Optional[Path] = None) -> Optional[Path]:
    """安裝程式留下的解除安裝程式（Program Files\\QELNetMeter\\unins000.exe）。"""
    base = (exe or Path(sys.executable)).resolve().parent
    for p in sorted(base.glob("unins*.exe")):
        return p
    return None


def _detached(cmd: List[str]) -> None:
    flags = 0x00000008 | 0x00000200 | 0x08000000      # DETACHED_PROCESS | NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    subprocess.Popen(cmd, creationflags=flags if sys.platform == "win32" else 0, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def retire(found: Path, stop: Callable[[], None], run: Callable[[List[str]], None] = _detached,
           as_system: Optional[bool] = None, exe: Optional[Path] = None) -> str:
    """移除自己：系統排程、登入啟動、防火牆規則；SYSTEM 身分時再安靜解除安裝（等這個程式結束後才跑）。"""
    from . import install

    log.info("這台電腦有量子工程平台桌面版（%s）：移除單獨的流量監看，改由桌面版監看", found)
    sysmode = install.running_as_system() if as_system is None else as_system
    try:
        install._schtasks("/Delete", "/TN", install.TASK, "/F")      # 不用 /End：/End 會連這個程式一起關掉
    except OSError:
        pass
    install.disable_autostart()
    install.firewall_rule(False)
    how = "stopped"
    un = uninstaller(exe) if sysmode else None
    if un is not None:
        comspec = os.environ.get("ComSpec", "cmd.exe")
        run([comspec, "/c", f'timeout /t 20 /nobreak >nul & "{un}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART'])
        how = "uninstall"
    stop()
    return how


class Retirer:
    """背景執行緒：每 10 分鐘檢查一次。agent 是 netmeter.agent.Agent。"""

    def __init__(self, agent, find: Callable[[], Optional[Path]] = qelapp_exe,
                 do: Callable[..., str] = retire) -> None:
        self.agent = agent
        self.find = find
        self.do = do
        self.done = ""

    def enabled(self) -> bool:
        if self.agent.info.get("agent") == "qelapp":          # 桌面版裡面的監看：不要移除自己
            return False
        if os.environ.get("QEL_NETMETER_RETIRE") == "0":
            return False
        return sys.platform == "win32" and bool(getattr(sys, "frozen", False)) or bool(os.environ.get("QEL_QELAPP_EXE"))

    def check(self) -> str:
        if not self.enabled() or self.done:
            return ""
        if self.agent.collect:
            return ""                                        # 代讀電腦：留著
        found = self.find()
        if found is None:
            return ""
        self.done = self.do(found, self.agent.stop.set)
        return self.done

    def loop(self) -> None:
        if self.agent.stop.wait(120):
            return
        while not self.agent.stop.is_set():
            try:
                if self.check():
                    return
            except Exception:  # noqa: BLE001
                log.exception("檢查桌面版")
            self.agent.stop.wait(CHECK_S)
