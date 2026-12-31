"""LabOne Data Server（1.0.47）：沒在跑就自己啟動、等儀器出現、版本不合時直接說要更新哪一個。

SHFQC+ 只跟 Data Server（ziDataServer）講話，繞不過它；但不用打開 LabOne 的畫面，也不用先在裡面按連線——
畫面只是 Data Server 的另一個使用者。裝了 LabOne 的 Windows 平常由 ziService 在背景啟動它（手冊 2.4.3、2.5.2）。

三個版本要一樣：zhinst 套件（跟著 Lab Control）、Data Server（這台裝的 LabOne）、儀器韌體（用 LabOne 更新）。
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Optional, Tuple

from ...core.errors import InstrumentError

PORT = 8004                  # Data Server 預設的埠
START_WAIT_S = 20.0          # 啟動 Data Server 最多等多久
FIND_WAIT_S = 25.0           # Data Server 剛啟動：最久約 20 秒才看得到儀器（手冊 2.5.7）
SEEN_WAIT_S = 6.0            # 本來就在跑：每秒找一次，早就該看得到了
EXE = "ziDataServer.exe" if os.name == "nt" else "ziDataServer"

# /zi/devices 的 STATUSFLAGS（跟 zhinst.toolkit 的 check_compatibility 同一組）
FW_OLD, FW_NEW, FW_UPDATING = (1 << 4 | 1 << 5), (1 << 6 | 1 << 7), 1 << 8


def is_local(host: str) -> bool:
    return host.strip().lower() in ("localhost", "127.0.0.1", "::1", socket.gethostname().lower())


def listening(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def find_server() -> Optional[Path]:
    """這台電腦的 ziDataServer；沒裝 LabOne → None。"""
    if os.name == "nt":
        roots = [os.environ.get(k) for k in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")]
        places = [Path(r) / "Zurich Instruments" / "LabOne" / "DataServer" / EXE for r in roots if r]
    else:
        places = [Path("/opt/zi/LabOneLinux64/DataServer") / EXE, Path("/usr/bin") / EXE]
    return next((p for p in places if p.is_file()), None)


def _running() -> bool:
    """Data Server 的程式已經在跑（剛開機、還沒開始聽）：同一台電腦不能跑兩個，只能等它。"""
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}", "/NH"], capture_output=True, text=True,
                             errors="replace", timeout=10, creationflags=0x08000000).stdout      # CREATE_NO_WINDOW
    except (OSError, subprocess.SubprocessError):
        return False
    return EXE.lower() in (out or "").lower()


def _launch(exe: Path) -> None:
    kw: Dict[str, Any] = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([str(exe)], cwd=str(exe.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **kw)


def ensure_server(host: str, port: int) -> bool:
    """這台電腦的 Data Server 沒在跑就啟動。傳回：是不是剛啟動（要多等一下才看得到儀器）。別台電腦的、
    自己改過埠的不管。"""
    if not is_local(host) or port != PORT or listening(host, port):
        return False
    if not _running():
        exe = find_server()
        if exe is None:
            raise InstrumentError("LabOne 的 Data Server 沒有在跑，這台電腦也找不到 LabOne。請先安裝 LabOne；"
                                  "LabOne 在別台電腦時，instruments.yaml 的 host 填那台電腦的 IP（不是儀器的 IP）")
        try:
            _launch(exe)
        except OSError as e:
            raise InstrumentError(f"啟動不了 LabOne 的 Data Server（{e}）。請打開一次 LabOne 再連線") from e
    for _ in range(int(START_WAIT_S / 0.5)):
        if listening(host, port):
            return True
        time.sleep(0.5)
    raise InstrumentError(f"等了 {START_WAIT_S:.0f} 秒，LabOne 的 Data Server 還沒準備好。請打開 LabOne 看有沒有錯誤訊息，再連線一次")


def _two(version: Any) -> Tuple[int, int]:
    a, b = str(version).split(".")[:2]
    return int(a), int(b)


def _name(version: Any) -> str:
    return "{}.{:02d}".format(*_two(version))


def package_version() -> Optional[str]:
    try:
        from zhinst.core import __version__
    except ImportError:
        return None
    return str(__version__)


def server_version(session: Any) -> Optional[str]:
    for node in ("fullversion", "version"):              # fullversion：LabOne 25.01 起
        try:
            return str(getattr(session.about, node)())
        except Exception:  # noqa: BLE001 - 讀不到就換下一個
            continue
    return None


def check_server(session: Any) -> None:
    """Data Server 要跟 zhinst 套件同一版；不同 → 說是哪一邊要更新。"""
    have, want = server_version(session), package_version()
    try:
        if have is None or want is None or _two(have) == _two(want):
            return
        older = _two(have) < _two(want)
    except ValueError:
        return                                            # 看不懂的版本寫法：交給 check_compatibility
    if older:
        raise InstrumentError(f"電腦上的 LabOne 是 {_name(have)}，這一版 Lab Control 要配 {_name(want)}。"
                              f"請安裝 LabOne {_name(want)}，再用它更新儀器韌體")
    raise InstrumentError(f"電腦上的 LabOne 是 {_name(have)}，比這一版 Lab Control 配的 {_name(want)} 新。"
                          f"請更新 Lab Control；還沒有新版時，先裝回 LabOne {_name(want)}")


def wait_visible(session: Any, serial: str, timeout: float) -> bool:
    """等 Data Server 找到這台儀器。False = 時間到了還沒看到。"""
    for i in range(max(1, int(timeout / 0.5))):
        if i:
            time.sleep(0.5)
        try:
            seen = ",".join(str(session.daq_server.getString(f"/zi/devices/{k}")) for k in ("visible", "connected"))
        except Exception:  # noqa: BLE001 - 問不到就直接試著連
            return True
        if serial.lower() in [s.strip().lower() for s in seen.split(",")]:
            return True
    return False


def check_firmware(session: Any, serial: str) -> None:
    """儀器韌體要跟 LabOne 同一版；不同 → 說在 LabOne 按哪個按鈕。"""
    try:
        info = json.loads(session.daq_server.getString("/zi/devices"))
        flags = int((info.get(serial.upper()) or {}).get("STATUSFLAGS") or 0)
    except Exception:  # noqa: BLE001 - 讀不到：交給 check_compatibility
        return
    have = server_version(session)
    labone = f"LabOne {_name(have)}" if have else "LabOne"
    care = "約 2 分鐘，中途不要拔線或關儀器電源"
    if flags & FW_UPDATING:
        raise InstrumentError(f"儀器正在更新韌體（{care}），完成後再連線")
    if flags & FW_OLD:
        raise InstrumentError(f"儀器韌體比電腦上的 {labone} 舊。打開 LabOne，在 {serial} 按「Upgrade FW」（{care}），完成後再連線")
    if flags & FW_NEW:
        raise InstrumentError(f"儀器韌體比電腦上的 {labone} 新。請更新 LabOne 與 Lab Control；"
                              f"要先用現在的版本，就在 LabOne 的 {serial} 按「Downgrade FW」（{care}）")


def hint(host: str, seen: Optional[bool]) -> str:
    """連不上時接在錯誤後面的下一步。seen：Data Server 有沒有看到儀器（None = 連 Data Server 就失敗了）。"""
    if seen is None:
        return ("請打開一次 LabOne 再連線" if is_local(host) else
                f"確認 host（{host}）是裝 LabOne 的那台電腦、不是儀器自己的 IP，而且那台的 Data Server 開放給別台電腦連線")
    if not seen:
        return "LabOne 找不到這台儀器：確認儀器電源開著（剛開機要等約 20 秒）、網路線或 USB 有接、序號正確"
    return "LabOne 看得到儀器但連不上：可能別台電腦的 LabOne 正連著它（同一時間只能一台電腦連），先在那邊中斷連線"


# ---- 掃頻進度 -------------------------------------------------------------------------------------
_watch = threading.local()                    # 這個執行緒正在跑的掃頻要回報給誰


@contextmanager
def sweep_progress(report: Callable[[int, int], None]) -> Iterator[None]:
    """with sweep_progress(cb): sweeper.run()  → 掃頻中約每 0.5 秒呼叫 cb(量完幾次, 總共幾次)。

    官方 Sweeper（zhinst.utils.shf_sweeper）自己會讀儀器的 result/acquired，但只印到終端機；這裡把印出來的那一步換成回報。
    不另外開連線讀，所以不影響掃頻。套件沒有這個函式（版本不同）→ 沒有回報，畫面改用時間估計。"""
    try:
        from zhinst.utils import shf_sweeper as mod
        real = mod._print_sweep_progress
    except (ImportError, AttributeError):
        yield
        return
    if not getattr(real, "labcontrol", False):
        def note(current, total, *a, **kw) -> None:
            to = getattr(_watch, "report", None)
            if to is None:
                real(current, total, *a, **kw)
            else:
                to(int(current), int(total))
        note.labcontrol = True                # type: ignore[attr-defined]
        mod._print_sweep_progress = note
    _watch.report = report
    try:
        yield
    finally:
        _watch.report = None
