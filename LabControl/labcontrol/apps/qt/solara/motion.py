"""The operating system's "reduce motion" setting (read once, again on activation).

1.0.36：從讀檔程式（LabLogViewer/main/app/solara/motion.py）複製。
"""

from __future__ import annotations

import subprocess
import sys

_cached: bool | None = None


def reduce_motion(refresh: bool = False) -> bool:
    global _cached
    if _cached is not None and not refresh:
        return _cached
    value = False
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                                 capture_output=True, text=True, timeout=1.5)
            value = out.stdout.strip() == "1"
        elif sys.platform.startswith("win"):
            import ctypes

            flag = ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(flag), 0):   # SPI_GETCLIENTAREAANIMATION
                value = not bool(flag.value)
    except Exception:
        value = False
    _cached = value
    return value
