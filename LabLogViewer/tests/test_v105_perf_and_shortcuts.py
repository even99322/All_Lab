import sys
import time
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def test_monitor_finds_the_busy_function_and_the_stall(qapp):
    from app.core.perf_monitor import PerformanceMonitor

    import sys
    previous_interval = sys.getswitchinterval()
    sys.setswitchinterval(0.0005)          # let the sampler thread win the GIL during the busy loop
    monitor = PerformanceMonitor()
    monitor.start()

    def busy_work():                       # stays on the UI thread for ~1 s
        end = time.perf_counter() + 1.0
        while time.perf_counter() < end:
            sum(range(2000))  # noqa

    busy_work()
    end = time.perf_counter() + 6.0
    while time.perf_counter() < end and not monitor.recent_stalls():
        QApplication.processEvents()
        time.sleep(0.02)
    monitor.stop()
    sys.setswitchinterval(previous_interval)
    places = [place for place, _share in monitor.top_places()]
    assert any("busy_work" in place for place in places), places
    assert any("busy_work" in stall.where and stall.seconds >= 0.15 for stall in monitor.recent_stalls()), \
        (monitor.top_places(6), monitor.total_samples, monitor._thread.is_alive())
    assert "UI thread" in monitor.report()


def test_monitor_records_lag_and_resource_samples(qapp):
    from app.core.perf_monitor import PerformanceMonitor

    monitor = PerformanceMonitor()
    monitor.start()
    end = time.perf_counter() + 8.0
    while time.perf_counter() < end and len(monitor.samples) < 3:
        QApplication.processEvents()
        time.sleep(0.01)
    monitor.stop()
    assert len(monitor.samples) >= 3
    assert all(s.widgets >= 0 and s.threads >= 1 for s in monitor.samples)


def test_performance_window_opens_and_closes(qapp):
    from app.gui.performance_window import PerformanceWindow

    window = PerformanceWindow()
    window.show()
    end = time.perf_counter() + 0.8
    while time.perf_counter() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert "UI lag" in window.summary.text()
    window.close()
    assert not window.monitor.running


def test_rss_is_readable():
    from app.core.perf_monitor import current_rss_mb

    assert current_rss_mb() > 10


def test_shortcut_update_only_touches_our_own_shortcuts(tmp_path, monkeypatch):
    from app.gui import windows_shortcuts as ws

    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    (desktop / ws.SHORTCUT_NAME).write_bytes(b"x")
    commands = []

    def fake(script):
        commands.append(script)
        return "changed"

    monkeypatch.setattr(ws, "_powershell", fake)
    monkeypatch.setattr(ws, "refresh_shell", lambda *_a: commands.append("refresh"))
    done = ws.update_shortcut_icons(2, folders=[desktop, tmp_path / "missing"], program=r"C:\x\LabLogViewer.exe",
                                    pinned=False)
    assert done == [str(desktop / ws.SHORTCUT_NAME)]
    assert "app_icon_2.ico" in commands[0] and "TargetPath -ieq" in commands[0]
    assert commands[-1] == "refresh"


def test_every_app_icon_has_an_ico():
    from app.gui import app_icon

    for number in range(1, app_icon.COUNT + 1):
        assert app_icon.icon_path(number).with_suffix(".ico").is_file()


def test_installer_choice_is_the_default_icon(tmp_path, monkeypatch):
    from app.settings.store import SettingsStore

    (tmp_path / "app_icon.txt").write_text("2", encoding="ascii")
    fake_exe = tmp_path / "LabLogViewer.exe"
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    assert SettingsStore(tmp_path / "settings.json").app_icon() == 2


def test_point_graph_stops_fps_measuring_and_follows_plot_appearance():
    import inspect
    from app.visualization3d.renderer import SurfaceRenderer

    fps = inspect.getsource(SurfaceRenderer._on_point_fps_changed)
    ensure = inspect.getsource(SurfaceRenderer._ensure_scatter_graph)
    assert "setMeasureFps(False)" in fps
    assert "apply_scientific_plot_appearance(self._plot_colors)" in ensure


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shortcuts")
def test_recreated_desktop_shortcut_carries_the_taskbar_app_id(tmp_path, monkeypatch):
    """Settings > Recreate Desktop shortcut: same AppUserModelID as the running program."""
    from app.gui import app_icon
    from app.gui import windows_shortcuts as ws

    (tmp_path / "Desktop").mkdir()
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(ws, "refresh_shell", lambda *_a: None)
    link = ws.create_desktop_shortcut(3)
    assert link == str(tmp_path / "Desktop" / ws.SHORTCUT_NAME) and (tmp_path / "Desktop" / ws.SHORTCUT_NAME).is_file()
    assert ws.shortcut_app_id(link) == app_icon.WINDOWS_APP_IDS["main"] == "LabLogViewer.App"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shortcuts")
def test_pinned_shortcuts_of_this_program_follow_the_icon(tmp_path, monkeypatch):
    """Taskbar pins (any name) that start this program or carry its taskbar ID get the icon and the ID;
    other programs' pins are left alone — no need to unpin and pin again after an update."""
    import subprocess

    from app.gui import windows_shortcuts as ws

    monkeypatch.setattr(ws, "refresh_shell", lambda *_a: None)
    pins = tmp_path / "TaskBar"
    pins.mkdir()
    program = sys.executable
    other = r"C:\Windows\System32\notepad.exe"

    def make(name, target):
        link = pins / name
        ws._powershell(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({ws._quote(str(link))});"
                       f"$s.TargetPath={ws._quote(target)};$s.Save()")
        return link

    ours = make("Some name.lnk", program)                  # a pin of this program (any name)
    stranger = make("Notepad.lnk", other)                  # another program's pin
    from_window = make("Pinned from window.lnk", other)    # a pin made from a running window: has our ID
    ws.set_shortcut_app_id(from_window)
    done = ws.update_shortcut_icons(3, folders=[], program=program, pinned=pins)
    assert sorted(done) == sorted([str(ours), str(from_window)])

    def icon_of(link):
        return ws._powershell(f"(New-Object -ComObject WScript.Shell).CreateShortcut({ws._quote(str(link))}).IconLocation").strip()

    assert icon_of(ours).lower().endswith("app_icon_3.ico,0") and icon_of(from_window).lower().endswith("app_icon_3.ico,0")
    assert "app_icon" not in icon_of(stranger).lower()
    assert ws.shortcut_app_id(ours) == ws.shortcut_app_id(from_window) == "LabLogViewer.App"
    assert ws.shortcut_app_id(stranger) == ""
    assert ws.update_shortcut_icons(5, folders=[], program=program, pinned=pins)        # icon changes again
    assert icon_of(ours).lower().endswith("app_icon_5.ico,0")


def test_sync_at_start_runs_once_per_version_and_icon(tmp_path, monkeypatch):
    from app.gui import windows_shortcuts as ws

    calls = []
    monkeypatch.setattr(ws, "can_sync", lambda: True)
    monkeypatch.setattr(ws, "update_shortcut_icons", lambda n, *a, **k: calls.append(n) or [])
    import app.core.external_state as es

    monkeypatch.setattr(es, "default_state_path", lambda name: tmp_path / name)
    ws.sync_at_start(5, "1.1.0")
    ws.sync_at_start(5, "1.1.0")                          # same version and icon: nothing to do
    ws.sync_at_start(2, "1.1.0")                          # icon changed while closed
    ws.sync_at_start(2, "1.1.1")                          # first start after an update
    assert calls == [5, 2, 2]
