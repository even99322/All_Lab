"""1.0.36：提示音（條件觸發）。

Windows：標準函式庫 winsound（不用另外裝套件）——叮咚 / 嗶用 Beep 在背景執行緒播，系統提示音用 MessageBeep。
其他系統：QApplication.beep()（系統提示音），每 0.4 秒一次。

1.0.41：加上音檔（sounds/*.wav）。Windows 用 winsound.PlaySound，macOS 用 afplay，Linux 用 paplay / aplay；
都在背景執行緒照順序播，不會卡住介面。找不到播放程式或音檔時退回系統提示音。

1.0.41：使用者匯入的音檔（只收 WAV）複製到 LAB/sounds/，樣式名稱是「user:<檔名>」。
"""
from __future__ import annotations

import logging
import re
import shutil
import wave
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple

from PyQt6 import QtCore, QtWidgets

log = logging.getLogger(__name__)

#: 樣式 → [(頻率 Hz, 毫秒)]；0 Hz = 停頓
PATTERNS = {"chime": [(988, 160), (784, 320), (0, 220)], "beep": [(1200, 180), (0, 200)]}

#: 樣式 → 音檔（在這個檔案旁邊的 sounds/ 資料夾）
SOUND_DIR = Path(__file__).resolve().parent / "sounds"
FILES = {
    "double_beep": "05-double-beep.wav",
    "tech_sweep": "09-tech-sweep.wav",
    "triple_urgent": "12-triple-urgent-beep.wav",
    "rising_alert": "13-rising-alert.wav",
    "two_tone": "16-two-tone-alert.wav",
    "electronic_alarm": "22-electronic-alarm.wav",
}
#: 音檔重複播放之間的停頓（秒）
GAP_S = 0.15


USER_PREFIX = "user:"


class SoundImportError(ValueError):
    """匯入的音檔不能用（訊息給使用者看）。"""


def user_dir() -> Path:
    """使用者匯入的音檔放這裡（LAB/sounds/）。"""
    from ...paths import lab_path

    return lab_path("sounds")


def is_user(style: str) -> bool:
    return str(style or "").startswith(USER_PREFIX)


def user_sounds() -> List[Tuple[str, str]]:
    """[(樣式, 顯示名稱)]：LAB/sounds/ 裡的 .wav，依名稱排序。"""
    d = user_dir()
    if not d.is_dir():
        return []
    return [(USER_PREFIX + p.name, p.stem) for p in sorted(d.glob("*.wav"), key=lambda p: p.name.lower())
            if p.is_file()]


def user_label(style: str) -> str:
    return Path(str(style)[len(USER_PREFIX):]).stem if is_user(style) else str(style)


def check_wav(path: Path) -> float:
    """看得懂的 WAV（PCM）→ 長度秒數；不行 → SoundImportError。"""
    if Path(path).suffix.lower() != ".wav":
        raise SoundImportError("只能匯入 WAV 音檔（.wav）；其他格式請先轉成 WAV")
    try:
        with wave.open(str(path), "rb") as w:
            n, rate = w.getnframes(), w.getframerate()
    except (wave.Error, EOFError, OSError) as e:
        raise SoundImportError(f"讀不了這個 WAV（可能不是一般的 PCM 格式）：{e}") from e
    if n <= 0 or rate <= 0:
        raise SoundImportError("這個 WAV 沒有聲音內容")
    return n / rate


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name)).strip(" .")
    return stem[:60] or "sound"


def _unique(d: Path, stem: str) -> Path:
    p, k = d / f"{stem}.wav", 2
    while p.exists():
        p, k = d / f"{stem}_{k}.wav", k + 1
    return p


def import_sound(src: str | Path, name: Optional[str] = None) -> str:
    """把 WAV 複製到 LAB/sounds/（同名自動加 _2）→ 回傳樣式「user:<檔名>」。"""
    src = Path(src)
    check_wav(src)
    d = user_dir()
    d.mkdir(parents=True, exist_ok=True)
    dest = _unique(d, _safe_stem(name or src.stem))
    shutil.copyfile(src, dest)
    return USER_PREFIX + dest.name


def rename_sound(style: str, new_name: str) -> str:
    """改匯入音檔的名稱 → 新樣式。"""
    p = sound_file(style)
    if p is None or not is_user(style):
        raise SoundImportError("只能改自己匯入的音檔")
    stem = _safe_stem(new_name)
    if stem == p.stem:
        return style
    dest = _unique(p.parent, stem)
    p.rename(dest)
    return USER_PREFIX + dest.name


def delete_sound(style: str) -> None:
    """刪掉匯入的音檔（內建的不能刪）。"""
    p = sound_file(style)
    if p is None or not is_user(style):
        raise SoundImportError("只能刪自己匯入的音檔")
    p.unlink()


def all_sounds() -> List[Tuple[str, str]]:
    """選單用：[(樣式, 顯示名稱)]：內建的 + 匯入的（🎵 開頭）。"""
    from ...measure.conditions import SOUNDS

    return list(SOUNDS.items()) + [(k, "🎵 " + t) for k, t in user_sounds()]


def sound_file(style: str) -> Optional[Path]:
    """樣式對應的音檔；不是音檔樣式或檔案不見了 → None。"""
    if is_user(style):
        name = Path(str(style)[len(USER_PREFIX):]).name        # 只取檔名，不會跑出 LAB/sounds/
        p = user_dir() / name
        return p if name and p.is_file() else None
    name = FILES.get(style)
    if not name:
        return None
    p = SOUND_DIR / name
    return p if p.is_file() else None


def _player() -> Optional[list]:
    """非 Windows 的播放程式（命令，不含檔名）；找不到 → None。"""
    if sys.platform == "darwin" and shutil.which("afplay"):
        return ["afplay"]
    for cmd in (["paplay"], ["aplay", "-q"]):
        if shutil.which(cmd[0]):
            return cmd
    return None


def play(style: str = "chime", repeat: int = 3) -> None:
    """不會卡住介面；同時觸發多次會各自播放。"""
    repeat = max(1, min(20, int(repeat or 1)))
    path = sound_file(style)
    if path is not None:
        if sys.platform == "win32":
            threading.Thread(target=_win_file, args=(path, repeat), name="labcontrol-sound", daemon=True).start()
            return
        cmd = _player()
        if cmd:
            threading.Thread(target=_run_file, args=(cmd, path, repeat), name="labcontrol-sound",
                             daemon=True).start()
            return
        style = "system"          # 沒有播放程式：退回系統提示音
    elif style in FILES or is_user(style):
        log.warning("找不到提示音音檔：%s，改用系統提示音", FILES.get(style) or user_label(style))
        style = "system"
    if sys.platform == "win32":
        threading.Thread(target=_win, args=(style, repeat), name="labcontrol-sound", daemon=True).start()
        return
    for k in range(repeat):
        QtCore.QTimer.singleShot(400 * k, QtWidgets.QApplication.beep)


def _win_file(path: Path, repeat: int) -> None:
    try:
        import winsound
    except ImportError:  # pragma: no cover
        return
    try:
        for k in range(repeat):
            if k:
                time.sleep(GAP_S)
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
    except Exception:  # noqa: BLE001 —— 沒有音效裝置之類：不影響量測
        log.debug("提示音播放失敗", exc_info=True)


def _run_file(cmd: list, path: Path, repeat: int) -> None:
    try:
        for k in range(repeat):
            if k:
                time.sleep(GAP_S)
            subprocess.run([*cmd, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=30, check=False)
    except Exception:  # noqa: BLE001
        log.debug("提示音播放失敗", exc_info=True)


def _win(style: str, repeat: int) -> None:
    try:
        import winsound
    except ImportError:  # pragma: no cover
        return
    try:
        for _ in range(repeat):
            if style == "system":
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                time.sleep(0.6)
                continue
            for hz, ms in PATTERNS.get(style, PATTERNS["chime"]):
                if hz:
                    winsound.Beep(hz, ms)
                else:
                    time.sleep(ms / 1000)
    except Exception:  # noqa: BLE001 —— 沒有音效裝置之類：不影響量測
        log.debug("提示音播放失敗", exc_info=True)
