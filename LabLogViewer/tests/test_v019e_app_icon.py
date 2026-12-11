"""v0.19E: the application icon can be chosen in Settings > Appearance (no licence)."""

from __future__ import annotations

import json

import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_seven_icons_and_two_3d_icons_ship_at_packaging_size():
    from PySide6.QtGui import QImage

    from app.gui import app_icon

    for number in range(1, app_icon.COUNT + 1):
        image = QImage(str(app_icon.icon_path(number)))
        assert not image.isNull() and image.width() == image.height() == 1024
    assert app_icon.COUNT == 7 and app_icon.DEFAULT == 5
    assert app_icon.THREE_D_COUNT == 6 and app_icon.THREE_D_DEFAULT == 1
    for number in range(1, app_icon.THREE_D_COUNT + 1):
        image = QImage(str(app_icon.three_d_icon_path(number)))
        assert not image.isNull() and image.width() == image.height() >= 512
        assert app_icon.three_d_icon_path(number).with_suffix(".ico").is_file()
    assert not app_icon.three_d_icon_path(7).exists()


def test_setting_is_saved_validated_and_applied(qapp, tmp_path):
    from app.gui.app_icon import app_icon, apply_app_icon
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    assert store.app_icon() == 5                        # the default (also the packaged app's icon)
    store.set_app_icon(3)
    assert json.loads((tmp_path / "settings.json").read_text())["general"]["app_icon"] == 3
    assert SettingsStore(tmp_path / "settings.json").app_icon() == 3
    for bad in (-1, 8, True, "2"):
        with pytest.raises(ValueError):
            store.set_app_icon(bad)
    (tmp_path / "broken.json").write_text(json.dumps({"general": {"app_icon": 9}}))
    assert SettingsStore(tmp_path / "broken.json").app_icon() == 5
    assert apply_app_icon(store) == 3
    assert qapp.windowIcon().cacheKey() == app_icon(3).cacheKey()


def test_settings_page_changes_the_icon_without_a_licence(qapp, tmp_path):
    from app.gui.app_icon import app_icon
    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog

    localizer = initialize_localization(qapp)
    dialog = SettingsDialog(localizer)
    buttons = dialog.app_icon_buttons
    assert len(buttons.buttons()) == 8 and dialog.app_icon_group.isEnabled()
    buttons.button(2).click()
    assert localizer.store.app_icon() == 2
    assert qapp.windowIcon().cacheKey() == app_icon(2).cacheKey()
    assert dialog.windowIcon().cacheKey() == app_icon(2).cacheKey()
    localizer.set_language("zh_TW")
    assert dialog.app_icon_group.title() == "App 圖示"
    localizer.set_language("en")
    dialog.close()


def _picture(path, width, height):
    from PySide6.QtGui import QColor, QImage

    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor("red"))
    assert image.save(str(path))
    return path


def test_custom_picture_is_imported_squared_and_selectable(qapp, tmp_path):
    from PySide6.QtGui import QImage

    from app.gui import app_icon
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    assert not app_icon.has_custom_icon(store)
    assert app_icon.app_icon(app_icon.CUSTOM, store).cacheKey() == app_icon.app_icon(5).cacheKey()   # no file: default
    target = app_icon.import_custom_icon(_picture(tmp_path / "wide.png", 400, 200), store)
    assert target == tmp_path / "custom_app_icon.png"
    image = QImage(str(target))
    assert image.width() == image.height() == 400                 # padded to a square, not stretched
    assert image.pixelColor(200, 2).alpha() == 0 and image.pixelColor(200, 200).red() == 255
    big = app_icon.import_custom_icon(_picture(tmp_path / "big.png", 3000, 1500), store)
    assert QImage(str(big)).width() == 1024
    store.set_app_icon(app_icon.CUSTOM)
    assert SettingsStore(tmp_path / "settings.json").app_icon() == 0
    assert app_icon.apply_app_icon(store) == 0
    assert qapp.windowIcon().cacheKey() == app_icon.app_icon(0, store).cacheKey()


def test_bad_pictures_are_refused_and_change_nothing(tmp_path):
    from app.gui import app_icon
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    (tmp_path / "not.png").write_text("hello")
    for bad in (tmp_path / "not.png", tmp_path / "missing.png", _picture(tmp_path / "tiny.png", 16, 16)):
        with pytest.raises(ValueError):
            app_icon.import_custom_icon(bad, store)
    assert not app_icon.has_custom_icon(store)


def test_settings_page_imports_a_picture_and_the_3d_icon_can_follow(qapp, tmp_path, monkeypatch):
    from app.gui import app_icon
    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog
    from app.settings.store import SettingsStore

    localizer = initialize_localization(qapp)
    localizer.store = SettingsStore(tmp_path / "settings.json")
    dialog = SettingsDialog(localizer)
    store = localizer.store
    custom = dialog.app_icon_buttons.button(0)
    assert custom.text() == "+" and store.app_icon() == 5
    monkeypatch.setattr(dialog, "_import_app_icon", lambda: dialog._import_app_icon_from(str(_picture(tmp_path / "mine.png", 300, 300))))
    custom.click()                                              # nothing imported yet: opens the import
    assert store.app_icon() == 0 and app_icon.has_custom_icon(store) and custom.isChecked() and custom.text() == ""
    dialog.app_icon_buttons.button(3).click()
    custom.click()                                              # now just selects it again
    assert store.app_icon() == 0

    assert len(dialog.three_d_icon_buttons.buttons()) == 7 and store.three_d_icon() == 5
    custom3d = dialog.three_d_icon_buttons.button(0)
    assert custom3d.text() == "+" and not app_icon.has_custom_icon(store, True)
    monkeypatch.setattr(dialog, "_import_three_d_icon", lambda: dialog._import_three_d_icon_from(
        str(_picture(tmp_path / "mine3d.png", 300, 200))))
    custom3d.click()                                            # nothing imported yet: opens the import
    assert store.three_d_icon() == 0 and app_icon.has_custom_icon(store, True) and custom3d.text() == ""
    assert (tmp_path / "custom_3d_icon.png").is_file() and store.app_icon() == 0
    assert app_icon.current_three_d_icon(store).cacheKey() == app_icon.three_d_icon(0, store).cacheKey()
    assert app_icon.three_d_icon(0, store).cacheKey() != app_icon.app_icon(0, store).cacheKey()
    assert SettingsStore(tmp_path / "settings.json").three_d_icon() == 0
    dialog.three_d_icon_buttons.button(6).click()
    assert store.three_d_icon() == 6
    dialog.three_d_icon_buttons.button(2).click()
    assert store.three_d_icon() == 2 and not store.three_d_icon_sync()
    assert app_icon.current_three_d_icon(store).cacheKey() == app_icon.three_d_icon(2).cacheKey()
    dialog.three_d_icon_sync.setChecked(True)
    assert store.three_d_icon_sync() and not dialog.three_d_icon_buttons.button(1).isEnabled()
    assert app_icon.current_three_d_icon(store).cacheKey() == app_icon.app_icon(0, store).cacheKey()
    dialog.three_d_icon_sync.setChecked(False)
    assert app_icon.current_three_d_icon(store).cacheKey() == app_icon.three_d_icon(2).cacheKey()
    dialog.close()


def test_3d_process_uses_the_3d_icon_and_the_3d_window_class_too(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QWidget

    from app.gui import app_icon
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    store.set_app_icon(2)
    monkeypatch.setattr(app_icon, "ROLE", "3d")
    app_icon.apply_app_icon(store)
    assert qapp.windowIcon().cacheKey() == app_icon.three_d_icon(5).cacheKey()
    monkeypatch.setattr(app_icon, "ROLE", "main")
    ThreeDAnalysisWindow = type("ThreeDAnalysisWindow", (QWidget,), {})
    YigMirrorFittingWindow = type("YigMirrorFittingWindow", (QWidget,), {})
    other, three_d, fitting = QWidget(), ThreeDAnalysisWindow(), YigMirrorFittingWindow()
    store.set_three_d_icon(5)
    app_icon.apply_app_icon(store)
    assert other.windowIcon().cacheKey() == app_icon.app_icon(2).cacheKey()
    assert three_d.windowIcon().cacheKey() == app_icon.three_d_icon(5).cacheKey()
    assert fitting.windowIcon().cacheKey() == app_icon.three_d_icon(5).cacheKey()
    store.set_three_d_icon_sync(True)                         # follow the app icon
    app_icon.apply_app_icon(store)
    assert fitting.windowIcon().cacheKey() == app_icon.app_icon(2).cacheKey()
    other.deleteLater(); three_d.deleteLater(); fitting.deleteLater()


def test_windows_taskbar_app_id_is_set_per_process_kind():
    """Windows: without an AppUserModelID the taskbar keeps python.exe's / the exe's icon."""
    import sys

    from app.gui import app_icon

    if sys.platform != "win32":
        assert app_icon.set_windows_app_id("main") is None
        return
    import ctypes
    from ctypes import wintypes

    for role, expected in (("main", "LabLogViewer.App"), ("3d", "LabLogViewer.Analysis3D"),
                           ("figure", "LabLogViewer.FigureBuilder"), ("other", "LabLogViewer.App")):
        assert app_icon.set_windows_app_id(role) == expected
        value = wintypes.LPWSTR()
        assert ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(value)) == 0
        assert value.value == expected
        ctypes.windll.ole32.CoTaskMemFree(value)


_OWNED_WINDOW_SCRIPT = r"""
import ctypes, sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QMainWindow, QDialog
from app.gui import app_icon
app = QApplication(sys.argv[:1])
keep = app_icon.install_taskbar_buttons(app)
hidden = QMainWindow()                        # like the 3D process's hidden Viewer
analysis = QMainWindow(hidden)                # like the Fitting / 3D window
dialog = QDialog(analysis)
analysis.show(); dialog.show(); app.processEvents()
user32 = ctypes.windll.user32
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
def flags(w):
    hwnd = int(w.winId())
    return int(bool(user32.GetWindow(hwnd, 4))), int(bool(user32.GetWindowLongPtrW(hwnd, -20) & 0x40000))
print("analysis", *flags(analysis)); print("dialog", *flags(dialog))
"""


def test_3d_process_windows_get_taskbar_buttons(tmp_path):
    """Windows: owned 3D / Fitting windows had no taskbar button; WS_EX_APPWINDOW gives them one."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    if sys.platform != "win32":
        pytest.skip("Windows taskbar")
    script = tmp_path / "owned.py"
    script.write_text(_OWNED_WINDOW_SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "windows"}
    result = subprocess.run([sys.executable, str(script), str(Path(__file__).resolve().parents[1])],
                            capture_output=True, text=True, timeout=60, env=env)
    lines = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
    assert lines.get("analysis") == "1 1", result.stdout + result.stderr   # owned, yet on the taskbar
    assert lines.get("dialog") == "1 0", result.stdout + result.stderr     # dialogs stay off the taskbar


_REFRESH_SCRIPT = r"""
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QMainWindow
from app.gui import app_icon
app = QApplication(sys.argv[:1])
app_icon.ROLE = "3d"
keep = app_icon.install_taskbar_buttons(app)
calls = []
real = app_icon.refresh_taskbar_button
app_icon.refresh_taskbar_button = lambda w: (calls.append(w), real(w))[1]
class Store:
    path = sys.argv[2]
    n = 5
    def app_icon(self): return 5
    def three_d_icon(self): return self.n
    def three_d_icon_sync(self): return False
store = Store()
hidden = QMainWindow(); window = QMainWindow(hidden)              # like the 3D window in the 3D process
app_icon.apply_app_icon(store); window.show(); app.processEvents()
print("buttoned", int(window in app_icon._BUTTONED))
print("refresh_works", int(real(window)))
calls.clear(); app_icon.apply_app_icon(store)                      # another setting saved: icon unchanged
print("same_icon_calls", len(calls))
store.n = 2; app_icon.apply_app_icon(store)                       # a new 3D icon chosen in Settings
print("new_icon_calls", len(calls))
"""


def test_3d_taskbar_button_is_rebuilt_when_the_icon_changes(tmp_path):
    """Windows: the taskbar keeps the icon a 3D-process button was made with (it was blank, and a new 3D icon
    never showed); the button is rebuilt after the icon is set — only when it really changed."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    if sys.platform != "win32":
        pytest.skip("Windows taskbar")
    script = tmp_path / "refresh.py"
    script.write_text(_REFRESH_SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "windows"}
    result = subprocess.run([sys.executable, str(script), str(Path(__file__).resolve().parents[1]),
                             str(tmp_path / "settings.json")], capture_output=True, text=True, timeout=60, env=env)
    lines = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
    out = result.stdout + result.stderr
    assert lines.get("buttoned") == "1", out
    assert lines.get("refresh_works") == "1", out
    assert lines.get("same_icon_calls") == "0", out
    assert lines.get("new_icon_calls") == "1", out


_RELAUNCH_SCRIPT = r"""
import ctypes, sys, uuid
from ctypes import wintypes
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QMainWindow
from app.gui import app_icon
app = QApplication(sys.argv[:1])
w = QMainWindow(); w.show(); app.processEvents()
ico = app_icon.icon_path(3).with_suffix(".ico")
print("set", int(app_icon.set_window_relaunch(w, ico)))
class Key(ctypes.Structure): _fields_ = [("fmtid", ctypes.c_ubyte * 16), ("pid", wintypes.DWORD)]
class Value(ctypes.Structure): _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("p", ctypes.c_void_p), ("pad", ctypes.c_void_p)]
iid = (ctypes.c_ubyte * 16)(*uuid.UUID("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99").bytes_le)
fmt = (ctypes.c_ubyte * 16)(*uuid.UUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3").bytes_le)
store = ctypes.c_void_p()
ctypes.windll.shell32.SHGetPropertyStoreForWindow(wintypes.HWND(int(w.winId())), ctypes.byref(iid), ctypes.byref(store))
t = ctypes.cast(ctypes.cast(store, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
get = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(Key), ctypes.POINTER(Value))(t[5])
for pid, name in ((5, "id"), (2, "command"), (3, "icon")):
    v = Value(); get(store, ctypes.byref(Key(fmt, pid)), ctypes.byref(v))
    print(name, ctypes.wstring_at(v.p) if v.vt == 31 and v.p else "")
"""


def test_main_windows_carry_relaunch_properties_for_pins(tmp_path):
    """Windows: a window pinned to the taskbar becomes a shortcut from these properties — the program's command,
    its taskbar ID and the chosen icon (from source it pinned python.exe with the Python icon before)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    if sys.platform != "win32":
        pytest.skip("Windows taskbar")
    script = tmp_path / "relaunch.py"
    script.write_text(_RELAUNCH_SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "windows"}
    result = subprocess.run([sys.executable, str(script), str(Path(__file__).resolve().parents[1])],
                            capture_output=True, text=True, timeout=60, env=env)
    lines = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
    out = result.stdout + result.stderr
    assert lines.get("set") == "1", out
    assert lines.get("id") == "LabLogViewer.App", out
    assert "main.py" in lines.get("command", "") or "LabLogViewer.exe" in lines.get("command", ""), out
    assert lines.get("icon", "").lower().endswith("app_icon_3.ico,0"), out
