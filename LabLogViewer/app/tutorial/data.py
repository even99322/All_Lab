"""Teaching material made on the spot (v1.1.0 beginner tutorial).

Simulated measurements only, written into a temporary database folder that is deleted when the tutorial ends —
no file of the user and no test file is used.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

import numpy as np

PREFIX = "LabLogViewer-tutorial-"
NAMES = {"zh": ("LabLogViewer 新手教學", "教學資料"), "en": ("LabLogViewer Tutorial", "Tutorial Data")}
RESONATOR = "Tutorial_Resonator_S21"
SWEEP = "Tutorial_YIG_Current_Sweep"
BACKGROUND = "Tutorial_Background_S21"


# Saved state the tutorial may change (view presets, marks, display settings, formulas, tags, 3D views …):
# put back as it was when the tutorial ends. Settings, notifications and the pet are left alone.
STATE_FILES = ("axis_presets.json", "comments.json", "data_fingerprints.json", "database_index.json",
               "marks.json", "named_views.json", "overlays.json", "stars.json", "tags.json",
               "three_d_states.json", "trusted_formulas.json", "viewer_display_states.json", "session.json")


def state_files() -> list[Path]:
    try:
        from app.core.data_location import state_path

        return [state_path(name) for name in STATE_FILES]
    except Exception:  # noqa: BLE001
        return []


def fitting_files() -> set[Path]:
    try:
        from app.core.data_location import fitting_dir

        return {p for p in fitting_dir().rglob("*") if p.is_file()}
    except Exception:  # noqa: BLE001
        return set()


def folder_name(lang: str) -> str:
    return NAMES["en" if lang == "en" else "zh"][1]


def make_database(lang: str = "en") -> Path:
    """A temporary database: one folder with a single trace, a current sweep and the background of the line."""
    from app.core.labber_convert import Axis, Chan, Sweep, write_labber_builtin

    clean_old()
    database, folder_label = NAMES["en" if lang == "en" else "zh"]
    root = Path(tempfile.mkdtemp(prefix=PREFIX)) / database      # the tree shows a readable name
    import atexit

    atexit.register(remove, root)                    # gone even when the program quits right after
    folder = root / folder_label
    folder.mkdir(parents=True)
    f = np.linspace(4.9e9, 5.1e9, 401)
    rng = np.random.default_rng(7)
    noise = lambda shape: 0.004 * (rng.standard_normal(shape) + 1j * rng.standard_normal(shape))  # noqa: E731
    # the cables and connectors: a delay, a slope and a ripple — what De-background divides out
    line = 0.7 * np.exp(-2j * np.pi * f * 2e-9) * (1 - 1.2 * (f - 5.0e9) / 1e9) \
        * (1 + 0.12 * np.exp(2j * np.pi * (f - 4.9e9) / 45e6))
    # the sample holder beyond the reference plane: a delay the background does not have (Viewer › phase delay)
    holder = np.exp(-2j * np.pi * f * 1.5e-9)
    s21 = (1 - 0.85 / (1 + 2j * (f - 5.0e9) / 6e6)) * line * holder + noise(f.shape)
    now = time.time()
    write_labber_builtin(Sweep(BACKGROUND, [], [Chan("VNA - S21", "", line + noise(f.shape), "VNA", "Frequency",
                                                     "Hz", f)],
                               created=now - 7200, comment="Simulated background: the line without the sample "
                                                           "(tutorial)."),
                         folder / f"{BACKGROUND}.hdf5")
    write_labber_builtin(Sweep(RESONATOR, [], [Chan("VNA - S21", "", s21, "VNA", "Frequency", "Hz", f)],
                               created=now - 3600, comment="Simulated resonator (tutorial)."),
                         folder / f"{RESONATOR}.hdf5")
    current = np.linspace(-1.0, 1.0, 61)
    f_yig = 5.0e9 + 80e6 * current                          # the YIG mode tuned by the current
    g = 15e6
    rows = []
    for fy in f_yig:
        chi = g ** 2 / (f - fy - 1j * 2e6)                 # a lossy YIG: |S21| stays ≤ 1 (passive)
        rows.append((1 - 0.85 / (1 + 2j * (f - 5.0e9 - chi) / 6e6)) * line * holder)
    s21_map = np.array(rows) + noise((current.size, f.size))
    write_labber_builtin(Sweep(SWEEP, [Axis("Current", "mA", current, "Source")],
                               [Chan("VNA - S21", "", s21_map, "VNA", "Frequency", "Hz", f)],
                               created=now, comment="Simulated anticrossing (tutorial)."),
                         folder / f"{SWEEP}.hdf5")
    return root


def remove(root) -> None:
    """Delete the whole temporary folder the teaching database lives in (nothing outside it)."""
    if not root:
        return
    temp = {Path(tempfile.gettempdir()), Path(tempfile.gettempdir()).resolve()}   # /var and /private/var on macOS
    for path in (Path(root), *Path(root).parents):
        if path.name.startswith(PREFIX) and path.parent in temp:
            shutil.rmtree(path, ignore_errors=True)
            return


def clean_old() -> None:
    """Folders left behind by a tutorial that did not end (the app quit or crashed)."""
    for path in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
        if path.is_dir() and time.time() - path.stat().st_mtime > 6 * 3600:
            shutil.rmtree(path, ignore_errors=True)


def is_tutorial(path) -> bool:
    return bool(path) and any(part.startswith(PREFIX) for part in Path(path).parts)
