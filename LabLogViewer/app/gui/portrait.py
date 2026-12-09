"""Portrait screens (v1.0.11): shared rules for the Browser, Viewer, 3D and Fitting windows.

The plot sits on top of every window at about the same place and size, wider than tall; the settings sit
below it in columns. A portrait monitor's bottom edge is usually close to the desk and hard to see, so
the windows keep a blank band there.
"""

from __future__ import annotations

PORTRAIT_BOTTOM_MARGIN = 40      # px left blank at the bottom of a window on a portrait screen


def apply_portrait_margin(window, portrait: bool) -> None:
    """Blank band at the bottom of ``window`` (a QMainWindow) on portrait screens; none otherwise."""
    window.setContentsMargins(0, 0, 0, PORTRAIT_BOTTOM_MARGIN if portrait else 0)
