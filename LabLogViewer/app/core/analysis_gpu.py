"""How the analysis process (Fitting and 3D windows) draws with the GPU.

Settings > Performance > Graphics (GPU) picks the drawing method. It applies only to the
separate analysis process, never the main window, and is read once when that process
starts (Qt reads these environment variables before the first window), so a change shows
the next time Fitting or 3D opens.

Safety: a non-automatic choice is "on trial" until a 3D surface has drawn or the process
has ended normally. If the process dies while on trial, the main process puts the choice
back to Automatic so 3D can open again.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

AUTO = "auto"
ALL_CHOICES = ("auto", "metal", "d3d11", "d3d12", "vulkan", "opengl", "software")
LABELS = {
    "auto": "Automatic", "metal": "Metal", "d3d11": "Direct3D 11", "d3d12": "Direct3D 12",
    "vulkan": "Vulkan", "opengl": "OpenGL", "software": "Compatibility (software drawing)",
}
TRIAL_NAME = "analysis_gpu_trial.json"
LAST_NAME = "analysis_gpu_last.json"
_API_NAMES = {"Metal": "Metal", "Direct3D11": "Direct3D 11", "Direct3D12": "Direct3D 12", "Vulkan": "Vulkan",
              "OpenGL": "OpenGL", "OpenGLRhi": "OpenGL", "Software": "Software"}
_confirmed = False


def choices(platform: str | None = None) -> tuple[str, ...]:
    """The options this computer can offer, Automatic first."""
    platform = platform or sys.platform
    if platform == "darwin":
        # No OpenGL: tested 2026-12-03 on macOS 15 / Intel UHD 630, the Qt Graphs 3D surface draws nothing
        # with QSG_RHI_BACKEND=opengl (no crash either, so the trial cannot catch it).
        return ("auto", "metal")
    if platform.startswith("win"):
        return ("auto", "d3d11", "d3d12", "vulkan", "opengl", "software")
    return ("auto", "vulkan", "opengl")


def effective(choice: str, platform: str | None = None) -> str:
    """A choice saved on another kind of computer counts as Automatic here."""
    return choice if choice in choices(platform) else AUTO


def environment(choice: str, platform: str | None = None) -> dict[str, str]:
    """Qt environment variables for a choice (empty for Automatic)."""
    platform = platform or sys.platform
    choice = effective(choice, platform)
    if choice == AUTO:
        return {}
    if choice == "software":                                  # Windows only: no graphics card at all
        return {"QSG_RHI_BACKEND": "d3d11", "QSG_RHI_PREFER_SOFTWARE_RENDERER": "1", "QT_OPENGL": "software"}
    env = {"QSG_RHI_BACKEND": choice}
    if choice == "opengl" and platform.startswith("win"):
        env["QT_OPENGL"] = "desktop"
    return env


def _logs() -> Path:
    from app.core.data_location import data_root

    folder = data_root() / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def trial_path() -> Path:
    return _logs() / TRIAL_NAME


def last_path() -> Path:
    return _logs() / LAST_NAME


# ---- analysis process ----------------------------------------------------------------------

def prepare_process(store=None) -> str:
    """Before QApplication in the analysis process: read the choice, set Qt's variables and
    start a trial for a non-automatic choice. Returns the choice in use."""
    global _confirmed
    try:
        if store is None:
            from app.settings.store import SettingsStore

            store = SettingsStore()
        choice = effective(store.analysis_gpu())
    except Exception:
        return AUTO
    os.environ["LABLOGVIEWER_ANALYSIS_GPU"] = choice
    for key, value in environment(choice).items():
        os.environ[key] = value
    _confirmed = False                                   # record what draws, also for Automatic
    if choice != AUTO:
        try:
            trial_path().write_text(json.dumps({"choice": choice, "pid": os.getpid()}), encoding="utf-8")
        except OSError:
            pass
    return choice


def end_trial() -> None:
    """The choice worked (a surface drew) or the process is ending normally."""
    try:
        trial_path().unlink(missing_ok=True)
    except OSError:
        pass


def renderer_ok() -> None:
    """A 3D renderer drew: end the trial and remember what drew it (once per process)."""
    global _confirmed
    if _confirmed or "LABLOGVIEWER_ANALYSIS_GPU" not in os.environ:   # only in the analysis process
        return
    _confirmed = True
    end_trial()
    record_last_used()


def record_last_used() -> None:
    try:
        from PySide6.QtQuick import QQuickWindow

        api = QQuickWindow.graphicsApi().name
    except Exception:
        api = ""
    info = {"api": _API_NAMES.get(api, api), "device": _device_name(),
            "choice": effective(os.environ.get("LABLOGVIEWER_ANALYSIS_GPU", AUTO))}
    try:
        last_path().write_text(json.dumps(info), encoding="utf-8")
    except OSError:
        pass


def _device_name() -> str:
    try:
        from PySide6.QtGui import QOffscreenSurface, QOpenGLContext

        context = QOpenGLContext()
        if not context.create():
            return ""
        surface = QOffscreenSurface()
        surface.setFormat(context.format())
        surface.create()
        if not context.makeCurrent(surface):
            return ""
        try:
            name = context.functions().glGetString(0x1F01)          # GL_RENDERER
        finally:
            context.doneCurrent()
        return str(name or "").strip()
    except Exception:
        return ""


# ---- main process --------------------------------------------------------------------------

def recover_after_crash(store) -> bool:
    """When the analysis process ended without finishing a trial, go back to Automatic.
    Returns True when the choice was reset."""
    path = trial_path()
    if not path.is_file():
        return False
    try:
        pid = int(json.loads(path.read_text(encoding="utf-8")).get("pid", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        pid = 0
    if pid and pid != os.getpid() and _alive(pid):
        return False                                          # still running (its trial is not over)
    try:
        path.unlink()
    except OSError:
        pass
    if store is None or not hasattr(store, "analysis_gpu") or store.analysis_gpu() == AUTO:
        return False
    store.set_analysis_gpu(AUTO)
    return True


def _alive(pid: int) -> bool:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(handle)
            return code.value == 259                                         # STILL_ACTIVE
        except Exception:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def last_used() -> dict | None:
    try:
        info = json.loads(last_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None
