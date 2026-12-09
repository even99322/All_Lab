"""v0.18D: 3D Surface in its own process, helper write guard, unresponsiveness watchdog."""

from __future__ import annotations

import os
import time

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _wait(qapp, predicate, timeout=40.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_helper_process_cannot_overwrite_shared_records(tmp_path):
    from app.core.external_state import atomic_write_json, restrict_writes

    try:
        restrict_writes({"three_d_states.json"})
        atomic_write_json(tmp_path / "stars.json", {"x": 1})
        atomic_write_json(tmp_path / "three_d_states.json", {"x": 1})
    finally:
        restrict_writes(None)
    assert not (tmp_path / "stars.json").exists()
    assert (tmp_path / "three_d_states.json").exists()


def test_process_mode_is_default_on_screen_and_off_in_tests(monkeypatch):
    from app.gui import three_d_process

    assert not three_d_process.process_mode_enabled()            # offscreen / pytest
    monkeypatch.setenv("LABLOGVIEWER_3D_PROCESS", "1")
    assert three_d_process.process_mode_enabled()
    program, arguments = three_d_process.child_command(["--three-d-window"])
    assert arguments[0].endswith("main.py") and arguments[-1] == "--three-d-window"


def test_3d_crash_only_closes_the_3d_process(qapp, tmp_path, monkeypatch):
    from tests.real_data import BIG_FILE
    from app.gui.three_d_process import ThreeDProcessHost

    if not BIG_FILE.exists():
        pytest.skip("Real 3D fixture unavailable")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")          # inherited by the child
    host = ThreeDProcessHost()
    crashes, messages = [], []
    host.crashed.connect(crashes.append)
    host.message.connect(messages.append)
    host.show(str(BIG_FILE), None)
    try:
        assert _wait(qapp, lambda: host.channel is not None), "3D process did not connect"
        shot = tmp_path / "child.png"
        host.send({"cmd": "grab", "path": str(shot)})
        assert _wait(qapp, lambda: any(m.get("cmd") == "grabbed" for m in messages))
        assert shot.stat().st_size > 1000
        os.kill(host.pid, 9)                                        # simulate a driver crash
        assert _wait(qapp, lambda: crashes, timeout=10)
        assert not host.is_running()
    finally:
        host.shutdown()


def test_watchdog_writes_a_report_when_the_ui_stalls(qapp, tmp_path, monkeypatch):
    from app.core import data_location, watchdog

    user = tmp_path / "user"
    (user / "Documents").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setattr(data_location, "legacy_sources", lambda: [])
    data_location._reset_for_tests()
    dog = watchdog.Watchdog(qapp, "test", threshold=1.0)
    recovered = []
    dog.recovered.connect(lambda seconds, report: recovered.append(report))
    try:
        qapp.processEvents()
        time.sleep(2.6)                                            # block the UI thread
        assert _wait(qapp, lambda: recovered, timeout=3)
        report = recovered[0]
        assert report and "unresponsive" in open(report, encoding="utf-8").read()
    finally:
        dog._stop.set()
        data_location._reset_for_tests()



def test_3d_channel_fits_a_long_temporary_folder(qapp, monkeypatch, tmp_path):
    """v0.19E: a temporary folder with a long path made the 3D channel fail to listen
    (socket paths are limited to about 104 bytes on macOS)."""
    import os

    from PySide6.QtCore import QDir
    from PySide6.QtNetwork import QLocalServer, QLocalSocket

    from app.gui.three_d_process import SOCKET_PATH_LIMIT, channel_name

    if os.name == "nt":
        pytest.skip("named pipes have no path limit")
    long_temp = tmp_path / ("a-very-long-temporary-folder-name-" * 3)
    long_temp.mkdir()
    monkeypatch.setenv("TMPDIR", str(long_temp) + "/")
    assert len(os.path.join(QDir.tempPath(), "lablogviewer-3d-1-abcdef12")) > SOCKET_PATH_LIMIT
    name = channel_name("lablogviewer-3d-1-abcdef12")
    assert len(os.fsencode(name)) <= SOCKET_PATH_LIMIT
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    assert server.listen(name), server.errorString()
    client = QLocalSocket()
    client.connectToServer(name)
    assert client.waitForConnected(3000)
    client.disconnectFromServer()
    server.close()


def test_analysis_window_runs_in_the_3d_process(qapp, tmp_path, monkeypatch):
    """The YIG analysis window opens in the separate process, asks the main Viewer
    for its trace, and the process exits once the window is closed."""
    from pathlib import Path

    from app.gui.three_d_process import ThreeDProcessHost

    data = Path(__file__).parent / "data" / "labcontrol_sim_sweep.nc"
    if not data.exists():
        pytest.skip("Simulated sweep fixture unavailable")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")          # inherited by the child
    host = ThreeDProcessHost()
    crashes, messages = [], []
    host.crashed.connect(crashes.append)
    host.message.connect(messages.append)

    def answer(message):
        if message.get("cmd") == "trace_request":
            host.send({"cmd": "trace_reply", "id": message["id"],
                       "trace": {"identity": "x", "channel": "VNA - S21", "entry": 2, "selection": [1, 2]}})

    host.message.connect(answer)
    host.open_fitting(str(data))
    try:
        assert _wait(qapp, lambda: host.channel is not None), "analysis process did not connect"
        assert host.opened == {"fitting"}
        shot = tmp_path / "fitting.png"
        host.send({"cmd": "grab_fitting", "path": str(shot)})
        assert _wait(qapp, lambda: any(m.get("cmd") == "grabbed" for m in messages))
        assert next(m for m in messages if m.get("cmd") == "grabbed")["ok"]
        assert shot.stat().st_size > 1000
        host.send({"cmd": "probe_trace"})
        assert _wait(qapp, lambda: any(m.get("cmd") == "probed" for m in messages))
        probed = next(m for m in messages if m.get("cmd") == "probed")
        assert probed["trace"]["channel"] == "VNA - S21" and probed["trace"]["selection"] == [1, 2]
        host.send({"cmd": "close_fitting"})
        assert _wait(qapp, lambda: not host.is_running(), timeout=15), "process kept running"
        assert not crashes
    finally:
        host.shutdown()


def test_viewer_sends_the_analysis_window_to_the_process(qapp, tmp_path, monkeypatch):
    from pathlib import Path

    from app.core.mark_store import MarkStore
    from app.core.named_view_store import NamedViewStore
    from app.core.viewer_display_state_store import ViewerDisplayStateStore
    from app.gui.main_window import MainWindow

    data = Path(__file__).parent / "data" / "labcontrol_sim_sweep.nc"
    if not data.exists():
        pytest.skip("Simulated sweep fixture unavailable")
    window = MainWindow(named_view_store=NamedViewStore(tmp_path / "v.json"),
                        mark_store=MarkStore(tmp_path / "m.json"),
                        viewer_display_state_store=ViewerDisplayStateStore(tmp_path / "d.json"))
    calls = []

    class FakeHost:
        opened = set()

        def open_fitting(self, path, coarse=False):
            calls.append((path, coarse))

        def relay_network(self):
            pass

        def send(self, message):
            calls.append(message)

    try:
        window.open_file(str(data))
        qapp.processEvents()
        monkeypatch.setenv("LABLOGVIEWER_3D_PROCESS", "1")
        monkeypatch.setattr(window, "_three_d_host", lambda: FakeHost())
        assert window._fitting_in_child()
        window._open_yig_fitting_window()
        window._open_coarse_in_analysis()
        assert calls == [(str(data), False), (str(data), True)]
        assert not window._yig_fitting_windows                      # nothing opened in this process
        window._on_3d_process_message({"cmd": "trace_request", "id": "r1"})
        reply = calls[-1]
        assert reply["cmd"] == "trace_reply" and reply["id"] == "r1"
        assert reply["trace"]["identity"] == window.experiment.data_identity
        assert isinstance(reply["trace"]["entry"], int)
        from app.network.workspace import workspace

        monkeypatch.setattr(workspace(), "role", "host")
        assert not window._fitting_in_child()                       # shared fitting stays here
    finally:
        window.close()


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def test_analysis_window_outlives_file_changes_and_the_viewer(qapp, tmp_path, monkeypatch):
    """Changing the Viewer's file keeps the analysis window; closing the Viewer (detach)
    leaves the process running until the analysis window itself is closed."""
    import shutil
    from pathlib import Path

    from app.gui.three_d_process import ThreeDProcessHost, _terminate

    data = Path(__file__).parent / "data" / "labcontrol_sim_sweep.nc"
    if not data.exists():
        pytest.skip("Simulated sweep fixture unavailable")
    other = tmp_path / "other.nc"
    shutil.copy(data, other)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    host = ThreeDProcessHost()
    crashes, messages = [], []
    host.crashed.connect(crashes.append)
    host.message.connect(messages.append)
    host.open_fitting(str(data))
    pid = None
    try:
        assert _wait(qapp, lambda: host.channel is not None), "analysis process did not connect"
        pid = host.pid
        host.follow_file(str(other))                                 # the Viewer opened another file
        host.send({"cmd": "status"})
        assert _wait(qapp, lambda: any(m.get("cmd") == "status" for m in messages))
        status = next(m for m in messages if m.get("cmd") == "status")
        assert status["fitting"] == [str(data.resolve())] and not status["three_d"]
        host.detach()                                                # the Viewer closes
        assert not host.is_running() and not crashes
        time.sleep(3)
        assert _pid_alive(pid), "the analysis process ended with the Viewer"
    finally:
        host.shutdown()
        if pid is not None and _pid_alive(pid):
            _terminate(pid)


def test_animation_demo_opens_in_the_analysis_process(qapp, tmp_path, monkeypatch):
    """v1.1.0: Analysis › Animation Demo… runs in the separate process, like the fitting window."""
    from pathlib import Path

    from app.gui.three_d_process import ThreeDProcessHost

    data = Path(__file__).parent / "data" / "labcontrol_sim_sweep.nc"
    if not data.exists():
        pytest.skip("Simulated sweep fixture unavailable")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")          # inherited by the child
    host = ThreeDProcessHost()
    crashes, messages = [], []
    host.crashed.connect(crashes.append)
    host.message.connect(messages.append)
    host.open_animation(str(data), {"channel": None, "entry": 0})
    try:
        assert _wait(qapp, lambda: host.channel is not None), "analysis process did not connect"
        assert host.opened == {"animation"}
        host.send({"cmd": "status"})
        assert _wait(qapp, lambda: any(m.get("cmd") == "status" for m in messages))
        status = next(m for m in messages if m.get("cmd") == "status")
        assert status["animation"] and not crashes
    finally:
        host.shutdown()
