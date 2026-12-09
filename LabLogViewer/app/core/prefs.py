"""Small per-user preferences (dialog folders, shortcuts, recent colormaps, window geometry).

Normally the platform's own store (QSettings "CCU QEL" / "LabLogViewer": the macOS plist, the Windows
registry). When LABLOGVIEWER_PREFS_FILE is set, an INI file there is used instead; the tests set it so
they never write into the real user's preferences (QSettings ignores HOME on macOS).
"""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings

ORGANIZATION = "CCU QEL"
APPLICATION = "LabLogViewer"


def prefs() -> QSettings:
    path = os.environ.get("LABLOGVIEWER_PREFS_FILE")
    if path:
        return QSettings(path, QSettings.Format.IniFormat)
    return QSettings(ORGANIZATION, APPLICATION)
