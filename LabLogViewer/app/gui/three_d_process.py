"""3D Surface and YIG analysis (fitting) windows in their own process.

GPU drivers are the most common source of native crashes. The 3D window
therefore runs in a separate LabLogViewer process: if it crashes or hangs,
only the 3D window closes and the Browser, Viewer and analysis windows keep
working (the Viewer offers to reopen it).

Parent  (Viewer)          ThreeDProcessHost: starts ``main.py --three-d-window``,
                          talks JSON lines over a QLocalSocket, reports crashes.
Child   (3D process)      run_child(): a hidden Viewer that owns the 3D window and
                          the analysis window (same controls, renderer, export,
                          fitting and annotation code). It exits once both are closed.

The child never writes shared records (stars, tags, marks, sessions,
settings ...); it may write only ``three_d_states.json`` (its own 3D view per
Data) and the fitting window's own files (its session and trusted formulas).
Settings are changed in the main process and pushed to the child; the operation
journal is sent back to it, and the fitting window asks the main process for the
Viewer's current trace (``trace_request`` / ``trace_reply``).
Set ``LABLOGVIEWER_3D_PROCESS=0`` to keep 3D in the main process.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

CHILD_FLAG = "--three-d-window"
STATE_FILE = "three_d_states.json"
CHILD_WRITABLE = {STATE_FILE, "trusted_formulas.json"}   # fitting sessions are written directly


def process_mode_enabled() -> bool:
    value = os.environ.get("LABLOGVIEWER_3D_PROCESS", "auto").strip().lower()
    if value in {"0", "off", "false", "no"}:
        return False
    if value in {"1", "on", "true", "yes"}:
        return True
    from PySide6.QtGui import QGuiApplication

    if QGuiApplication.platformName() in {"offscreen", "minimal"} or "PYTEST_CURRENT_TEST" in os.environ:
        return False
    return True


# macOS / Linux keep a local channel as a socket file in the temporary folder, and such
# paths may be at most about 104 bytes; a long temporary folder made listen() fail.
SOCKET_PATH_LIMIT = 100


def channel_name(name: str) -> str:
    """A local channel name that always fits: the short name normally, or a full path in
    /tmp when the temporary folder's path is too long (Windows uses named pipes: no limit)."""
    if os.name == "nt":
        return name
    from PySide6.QtCore import QDir

    if len(os.fsencode(os.path.join(QDir.tempPath(), name))) <= SOCKET_PATH_LIMIT:
        return name
    return os.path.join("/tmp", name)


def child_command(arguments: list[str]) -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):                 # packaged app: the executable is the entry point
        return sys.executable, list(arguments)
    main = Path(__file__).resolve().parents[2] / "main.py"
    return sys.executable, [str(main), *arguments]


class _Channel(QObject):
    """Newline-delimited JSON messages over a local socket."""

    def __init__(self, socket: QLocalSocket, on_message, parent=None):
        super().__init__(parent)
        self.socket = socket
        self._buffer = b""
        self._on_message = on_message
        socket.readyRead.connect(self._read)

    def send(self, message: dict) -> None:
        if self.socket.state() == QLocalSocket.LocalSocketState.ConnectedState:
            self.socket.write((json.dumps(message) + "\n").encode("utf-8"))
            self.socket.flush()

    def _read(self) -> None:
        self._buffer += bytes(self.socket.readAll())
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            try:
                message = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            if isinstance(message, dict):
                self._on_message(message)


# -- main process ----------------------------------------------------------------
class ThreeDProcessHost(QObject):
    """Owns one isolated 3D / analysis process for one Viewer.

    The process is started detached: when the Viewer closes it is only told to
    ``detach``, and it keeps running while an analysis window is open, so closing
    the Viewer (or the whole program) never interrupts a running fit."""

    crashed = Signal(str)
    message = Signal(dict)

    START_TIMEOUT_MS = 60000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pid: int | None = None
        self.server: QLocalServer | None = None
        self.channel: _Channel | None = None
        self._queue: list[dict] = []
        self._stopping = False
        self._init_file: str | None = None
        self._start_timer: QTimer | None = None
        self.opened: set[str] = set()                    # "3d" / "fitting": what to reopen after a crash

    def is_running(self) -> bool:
        return self.pid is not None

    def show(self, path: str, state: dict | None) -> None:
        self.opened.add("3d")
        if self.is_running():
            self.send({"cmd": "open", "path": path, "state": state})
            self.send({"cmd": "raise"})
            return
        self._start(path, state)

    def open_fitting(self, path: str, coarse: bool = False) -> None:
        """The YIG analysis window, in the same process as the 3D window."""
        self.opened.add("fitting")
        if self.is_running():
            self.send({"cmd": "fitting", "path": path, "coarse": bool(coarse)})
            return
        self._start(path, None, opening="coarse" if coarse else "fitting")

    def open_animation(self, path: str, start: dict | None = None) -> None:
        """The Animation Demo window (v1.1.0), in the same process as the analysis windows."""
        self.opened.add("animation")
        if self.is_running():
            self.send({"cmd": "animation", "path": path, "start": start or {}})
            return
        self._start(path, {"start": start or {}}, opening="animation")

    def follow_file(self, path: str) -> None:
        """The Viewer opened another file: the 3D window follows it (analysis windows stay)."""
        if self.is_running():
            self.send({"cmd": "open", "path": path, "state": None, "follow": True})

    def send(self, message: dict) -> None:
        if self.channel is not None:
            self.channel.send(message)
        elif self.is_running():
            self._queue.append(message)

    def detach(self) -> None:
        """The Viewer is closing: the 3D window closes, open analysis windows keep running."""
        if not self.is_running():
            return
        self._stopping = True
        if self.channel is not None:
            self.channel.send({"cmd": "detach"})
            self.channel.socket.waitForBytesWritten(1000)
        self._forget()

    def shutdown(self) -> None:
        """Close everything in the process (tests, or an explicit quit)."""
        if not self.is_running():
            return
        self._stopping = True
        pid = self.pid
        if self.channel is not None:
            self.channel.send({"cmd": "quit"})
            self.channel.socket.waitForDisconnected(2500)
        if self.channel is not None and self.channel.socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
            _terminate(pid)
        self._forget()

    def _start(self, path: str, state: dict | None, opening: str = "3d") -> None:
        self._stopping = False
        _recover_gpu_choice()                              # a trial left by a process that died
        try:
            _crash_log_path().unlink(missing_ok=True)
        except OSError:
            pass
        name = channel_name(f"lablogviewer-3d-{os.getpid()}-{uuid.uuid4().hex[:8]}")
        QLocalServer.removeServer(name)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)   # this user only
        self.server.newConnection.connect(self._connected)
        if not self.server.listen(name):
            self.crashed.emit(f"Could not start the 3D process channel: {self.server.errorString()}")
            return
        handle, self._init_file = tempfile.mkstemp(prefix="lablogviewer-3d-", suffix=".json")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump({"path": path, "state": state, "opening": opening}, stream)
        program, arguments = child_command([CHILD_FLAG, "--server", name, "--init", self._init_file])
        ok, pid = QProcess.startDetached(program, arguments, os.getcwd())
        if not ok:
            self._forget()
            self.crashed.emit("The 3D process could not be started.")
            return
        self.pid = int(pid)
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._start_timed_out)
        self._start_timer.start(self.START_TIMEOUT_MS)

    def _start_timed_out(self) -> None:
        if self.channel is None and self.is_running():
            _terminate(self.pid)
            self._ended("did not start")

    def _connected(self) -> None:
        socket = self.server.nextPendingConnection()
        if socket is None:
            return
        if self._start_timer is not None:
            self._start_timer.stop()
        self.channel = _Channel(socket, self._on_message, self)
        socket.disconnected.connect(self._disconnected)
        self.server.close()                                # one child per channel
        for message in self._queue:
            self.channel.send(message)
        self._queue.clear()

    def _on_message(self, message: dict) -> None:
        if message.get("cmd") == "bye":                    # a normal exit, not a crash
            self._stopping = True
            return
        self.message.emit(message)

    def _disconnected(self) -> None:
        self._ended("crash")

    def _ended(self, reason: str) -> None:
        crashed = not self._stopping
        self._forget()
        if crashed and _recover_gpu_choice():
            reason += "\n\n" + _gpu_reset_note()
        if crashed:
            try:
                detail = _crash_log_path().read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                detail = ""
            if detail:
                reason += "\n\n" + detail[-6000:]
            self.crashed.emit(reason)
        else:
            self.opened.clear()

    def _forget(self) -> None:
        """Drop the link to the process (it may keep running on its own)."""
        if self._start_timer is not None:
            self._start_timer.stop()
            self._start_timer = None
        channel, self.channel = self.channel, None
        if channel is not None:
            try:
                channel.socket.disconnected.disconnect(self._disconnected)
            except (RuntimeError, TypeError):
                pass
        self._queue.clear()
        self.pid = None
        if self.server is not None:
            self.server.close()
            self.server = None
        if self._init_file:
            Path(self._init_file).unlink(missing_ok=True)
            self._init_file = None


def _terminate(pid: int | None) -> None:
    """Force a stuck child to end (SIGKILL on macOS / Linux, TerminateProcess on Windows)."""
    if not pid:
        return
    import signal

    try:
        os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
    except (OSError, ProcessLookupError):
        pass


# -- 3D process ------------------------------------------------------------------
class _ThreeDStates:
    """Last 3D view per Data, written only by 3D processes (read-merge-write)."""

    def __init__(self):
        from app.core.external_state import default_state_path

        self.path = default_state_path(STATE_FILE)

    def get(self, key: str) -> dict | None:
        from app.core.external_state import load_json_state

        data = load_json_state(self.path, {}).value
        value = data.get(key) if isinstance(data, dict) else None
        return value if isinstance(value, dict) else None

    def put(self, key: str, state: dict) -> None:
        from app.core.external_state import atomic_write_json, load_json_state

        data = load_json_state(self.path, {}).value
        data = data if isinstance(data, dict) else {}
        data[key] = state
        atomic_write_json(self.path, data)


_child_crash_stream = None


def _recover_gpu_choice() -> bool:
    """Main process: undo a GPU choice whose trial the analysis process never finished."""
    try:
        from app.core.analysis_gpu import recover_after_crash
        from app.localization import get_localization_manager

        return recover_after_crash(getattr(get_localization_manager(), "store", None))
    except Exception:
        return False


def _gpu_reset_note() -> str:
    try:
        from app.localization import get_localization_manager

        if get_localization_manager().language == "zh_TW":
            return "GPU：設定 › 效能 的「擬合與 3D 的繪圖方式」已改回「自動」。"
    except Exception:
        pass
    return "GPU: Settings > Performance > Fitting & 3D drawing method was put back to Automatic."


def _crash_log_path() -> Path:
    from app.core.data_location import data_root

    folder = data_root() / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "three_d_native_crash.txt"


def keep_on_screen(window) -> None:
    """1.1.2 Windows: an analysis window belongs to a Viewer of this process that is never shown, and Windows
    placed it centred on that Viewer: left of every monitor (with two screens, x ≈ -1900), so the fitting window
    and the tutorial's light and card on it were nowhere to be seen. A window that is on no screen is moved to the
    screen under the mouse (where its button was just clicked), and made to fit it."""
    from PySide6.QtGui import QCursor, QGuiApplication

    try:
        frame = window.frameGeometry()
        screens = QGuiApplication.screens()
        if not screens or any(s.availableGeometry().intersects(frame) for s in screens):
            return
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        width = min(window.width(), area.width() - 40)
        height = min(window.height(), area.height() - 60)
        if (width, height) != (window.width(), window.height()):
            window.resize(width, height)
        window.move(area.center() - window.rect().center())
    except RuntimeError:
        pass


def run_child(argv: list[str]) -> int:
    """Entry point of the isolated 3D process (``main.py --three-d-window``)."""
    import argparse

    from PySide6.QtWidgets import QApplication

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--server", required=True)
    parser.add_argument("--init", required=True)
    options, _unknown = parser.parse_known_args(argv)
    os.environ["LABLOGVIEWER_3D_PROCESS"] = "0"          # the 3D window lives here, in-process
    from app.core import analysis_gpu

    analysis_gpu.prepare_process()                       # Settings > Performance > GPU, before Qt starts

    app = QApplication(sys.argv[:1])
    app.setApplicationName("LabLogViewer")
    from app.core import gui_gc

    gui_gc.install(app)                                  # v1.0.11: GC only on the GUI thread (see gui_gc.py)
    from app.gui.glass_scrollbars import install_glass_scrollbars

    from app.solara.style import install_solara_style

    install_solara_style(app)        # glass when Solara is off, Solara otherwise
    from app.gui.text_zoom_guard import install_text_zoom_guard

    install_text_zoom_guard(app)     # scrolling text never changes its size
    from app.core.data_location import data_root
    from app.core.external_state import restrict_writes

    data_root()
    restrict_writes(CHILD_WRITABLE)
    try:
        import faulthandler

        global _child_crash_stream
        _child_crash_stream = _crash_log_path().open("w", encoding="utf-8")
        faulthandler.enable(file=_child_crash_stream, all_threads=True)
    except (OSError, RuntimeError, ValueError):
        pass
    from app.localization import initialize_localization
    from app.gui import app_icon as app_icon_module
    from app.theme import initialize_theme

    app_icon_module.ROLE = "3d"
    # Windows: 3D / Fitting / Animation windows get taskbar buttons (one group for every 3D process).
    _taskbar_buttons = app_icon_module.install_taskbar_buttons(app)  # noqa: F841 - keeps the filter alive

    localizer = initialize_localization(app)
    theme = initialize_theme(app, localizer.store)
    from app.core.cpu_threads import apply_cpu_threads, three_d_threads

    apply_cpu_threads(three_d_threads(localizer.store.cpu_threads()))
    from app.core.watchdog import install_watchdog

    install_watchdog(app, "3d")
    from app.gui.effects import install_effects

    install_effects(app)

    try:
        init = json.loads(Path(options.init).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return 2
    from app.gui.main_window import MainWindow

    import time

    from PySide6.QtCore import QEvent

    states = _ThreeDStates()
    viewer = MainWindow()                                  # hidden: owns the 3D window, follows the main Viewer
    fit_viewers: dict[str, MainWindow] = {}                # hidden: one per analysed file, never follows
    socket = QLocalSocket()
    channel = _Channel(socket, lambda message: handle(message))
    current = {"key": None, "loading": False, "detached": False}
    replies: dict[str, dict] = {}
    waiting = {"on": False}

    def journal(label, **details) -> None:
        if not current["loading"]:                         # the main Viewer already logs opening the file
            channel.send({"cmd": "journal", "label": str(label),
                          "details": {key: str(value) for key, value in details.items()}})

    def remote_trace() -> dict:
        """Ask the main Viewer for its current trace (the fitting window's "From Viewer")."""
        if current["detached"] or socket.state() != QLocalSocket.LocalSocketState.ConnectedState:
            raise ValueError("Viewer 已關閉，無法從 Viewer 帶入 Trace；請直接在此視窗選資料。")
        request_id = uuid.uuid4().hex
        channel.send({"cmd": "trace_request", "id": request_id})
        deadline = time.monotonic() + 3.0
        waiting["on"] = True
        try:
            while (request_id not in replies and time.monotonic() < deadline
                   and socket.state() == QLocalSocket.LocalSocketState.ConnectedState):
                socket.waitForReadyRead(100)
                channel._read()                            # readyRead is not re-emitted inside a read
        finally:
            waiting["on"] = False
        reply = replies.pop(request_id, None)
        if reply is None:
            raise ValueError("The Viewer did not answer; try again.")
        return reply

    def setup(window: MainWindow) -> MainWindow:
        window.settings_opener = lambda page: channel.send({"cmd": "show_settings", "page": page})
        window.network_opener = lambda: channel.send({"cmd": "show_network"})
        window.operation_journal = journal
        window.remote_trace = remote_trace
        return window

    setup(viewer)

    def fitting_windows() -> list:
        return [window for fit_viewer in fit_viewers.values() for window in fit_viewer._yig_fitting_windows.values()]

    def animation_windows() -> list:
        return [getattr(fv, "_animation_window", None) for fv in fit_viewers.values()]

    def visible_windows() -> list:
        windows = [viewer._three_d_window, *fitting_windows(), *animation_windows()]
        return [window for window in windows if window is not None and window.isVisible()]

    def finish() -> None:
        save_state()
        if socket.state() == QLocalSocket.LocalSocketState.ConnectedState:
            channel.send({"cmd": "bye"})                   # a normal exit, not a crash
            socket.waitForBytesWritten(1000)
        analysis_gpu.end_trial()
        app.quit()

    def maybe_quit() -> None:
        if not visible_windows():
            finish()

    class _CloseWatcher(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt API spelling
            if event.type() in (QEvent.Type.Close, QEvent.Type.Hide):
                QTimer.singleShot(0, maybe_quit)
            return False

    close_watcher = _CloseWatcher()

    def save_state() -> None:
        state = viewer._current_viewer_display_state() if viewer.experiment is not None else None
        if current["key"] and isinstance(state, dict) and isinstance(state.get("three_d"), dict):
            states.put(current["key"], state["three_d"])

    def load(path: str) -> bool:
        key = str(Path(path).resolve()) if path else None
        if viewer.experiment is not None and key == current["key"]:
            return True
        if viewer.experiment is not None:
            save_state()
        current["loading"] = True
        try:
            viewer.open_file(path)
        finally:
            current["loading"] = False
        if viewer.experiment is None:
            return False
        current["key"] = key
        return True

    def open_path(path: str, fallback: dict | None, follow: bool = False) -> None:
        had_3d = viewer._three_d_window is not None and viewer._three_d_window.isVisible()
        if follow and not had_3d:
            return                                         # only analysis windows are open: they stay on their file
        if not load(path):
            return
        state = states.get(current["key"]) or fallback
        if isinstance(state, dict):
            viewer._restore_display_state({"mode": "3d", "three_d": state})
        window = viewer.open_3d_window()
        if window is not None and not getattr(window, "_child_hooked", False):
            window._child_hooked = True
            window.closed.connect(lambda: (save_state(), QTimer.singleShot(0, maybe_quit)))

    def open_fitting(path: str, coarse: bool) -> None:
        """Each analysed file has its own hidden Viewer, so the 3D window following the
        main Viewer to another file never closes an analysis window (or its running fit)."""
        key = str(Path(path).resolve()) if path else ""
        fit_viewer = fit_viewers.get(key)
        if fit_viewer is None:
            fit_viewer = setup(MainWindow())
            current["loading"] = True
            try:
                fit_viewer.open_file(path)
            finally:
                current["loading"] = False
            if fit_viewer.experiment is None:
                fit_viewer.deleteLater()
                QTimer.singleShot(0, maybe_quit)
                return
            fit_viewers[key] = fit_viewer
        if coarse:
            fit_viewer._open_coarse_in_analysis()
        else:
            fit_viewer._open_yig_fitting_window()
        for window in fit_viewer._yig_fitting_windows.values():
            if not getattr(window, "_child_hooked", False):
                window._child_hooked = True
                window.installEventFilter(close_watcher)
            window.showNormal()
            keep_on_screen(window)
            window.raise_()
            window.activateWindow()

    def analysed_viewer(path: str):
        """The hidden Viewer of an analysed file (shared by its fitting and animation windows)."""
        key = str(Path(path).resolve()) if path else ""
        fit_viewer = fit_viewers.get(key)
        if fit_viewer is None:
            fit_viewer = setup(MainWindow())
            current["loading"] = True
            try:
                fit_viewer.open_file(path)
            finally:
                current["loading"] = False
            if fit_viewer.experiment is None:
                fit_viewer.deleteLater()
                QTimer.singleShot(0, maybe_quit)
                return None
            fit_viewers[key] = fit_viewer
        return fit_viewer

    def open_animation(path: str, start: dict | None) -> None:
        fit_viewer = analysed_viewer(path)
        if fit_viewer is None:
            return
        window = fit_viewer.show_animation_window(start or {})
        if window is not None:
            keep_on_screen(window)
        if window is not None and not getattr(window, "_child_hooked", False):
            window._child_hooked = True
            window.installEventFilter(close_watcher)

    def detach() -> None:
        """The main Viewer is gone: close 3D, keep analysis windows (and their fits) running."""
        if current["detached"]:
            return
        current["detached"] = True
        window = viewer._three_d_window
        try:
            if window is not None and window.isVisible():
                window.close()
        except RuntimeError:                               # already gone: the process is quitting
            pass
        QTimer.singleShot(0, maybe_quit)

    def reload_settings() -> None:
        from app.settings.store import SettingsStore

        store = localizer.store
        store._payload = SettingsStore(store.path)._payload
        theme.set_mode(store.appearance())
        theme.set_scientific_plot_appearance(store.scientific_plot_appearance())
        theme.set_export_plot_background(store.export_plot_background())
        theme.set_glass_material(*store.glass_material(), final=True)
        localizer.set_language(store.language())
        from app.gui.app_icon import apply_app_icon

        apply_app_icon(store)
        apply_cpu_threads(three_d_threads(store.cpu_threads()))
        if viewer._three_d_window is not None:
            viewer._three_d_window.refresh_export_style()

    def handle(message: dict) -> None:
        command = message.get("cmd")
        if command == "trace_reply":
            replies[str(message.get("id"))] = message.get("trace") or {}
            return
        if waiting["on"]:                                  # answer the pending request first
            QTimer.singleShot(0, lambda m=message: handle(m))
            return
        window = viewer._three_d_window
        if command == "open" and isinstance(message.get("path"), str):
            open_path(message["path"], message.get("state"), follow=bool(message.get("follow")))
        elif command == "fitting" and isinstance(message.get("path"), str):
            open_fitting(message["path"], bool(message.get("coarse")))
        elif command == "animation" and isinstance(message.get("path"), str):
            open_animation(message["path"], message.get("start") if isinstance(message.get("start"), dict) else {})
        elif command == "raise" and window is not None:
            window.showNormal()
            window.raise_()
            window.activateWindow()
        elif command == "settings":
            reload_settings()
        elif command == "network" and isinstance(message.get("status"), dict):
            from app.gui.network_panel import set_relayed_status

            set_relayed_status(message["status"])
        elif command == "grab" and window is not None and isinstance(message.get("path"), str):
            window.grab().save(message["path"])              # diagnostics / tests
            channel.send({"cmd": "grabbed", "path": message["path"]})
        elif command == "grab_fitting" and isinstance(message.get("path"), str):
            shown = [w for w in fitting_windows() if w.isVisible()]
            if shown:
                shown[-1].grab().save(message["path"])     # diagnostics / tests
            channel.send({"cmd": "grabbed", "path": message["path"], "ok": bool(shown)})
        elif command == "probe_trace":                      # diagnostics / tests: one "From Viewer" round trip
            try:
                channel.send({"cmd": "probed", "trace": remote_trace()})
            except ValueError as error:
                channel.send({"cmd": "probed", "error": str(error)})
        elif command == "status":                           # diagnostics / tests
            channel.send({"cmd": "status", "three_d": bool(window is not None and window.isVisible()),
                          "fitting": sorted(key for key, fv in fit_viewers.items()
                                            if any(w.isVisible() for w in fv._yig_fitting_windows.values())),
                          "animation": sorted(key for key, fv in fit_viewers.items()
                                              if getattr(fv, "_animation_window", None) is not None
                                              and fv._animation_window.isVisible())})
        elif command == "tutorial":                         # v1.1.0: the beginner tutorial's steps in this window
            from app.tutorial.tour import run_block

            class _Windows:
                @staticmethod
                def fit_window():
                    shown = [w for w in fitting_windows() if w.isVisible()]
                    return shown[-1] if shown else None

                @staticmethod
                def three_d_window():
                    shown = viewer._three_d_window
                    return shown if shown is not None and shown.isVisible() else None

            run_block(str(message.get("block") or ""), str(message.get("lang") or "en"), _Windows, channel.send)
        elif command == "tutorial_stop":
            from app.tutorial.tour import stop_block

            stop_block()
        elif command == "close_fitting":
            for other in fitting_windows():
                other.close()
        elif command == "detach":
            detach()
        elif command == "quit":
            for other in visible_windows():
                other.close()
            finish()

    socket.disconnected.connect(detach)                    # main process gone: analysis windows stay
    socket.connectToServer(options.server)
    if not socket.waitForConnected(5000):
        return 3
    app.setQuitOnLastWindowClosed(False)
    opening = init.get("opening", "3d")
    if opening in ("fitting", "coarse"):
        open_fitting(init.get("path", ""), opening == "coarse")
    elif opening == "animation":
        state = init.get("state") if isinstance(init.get("state"), dict) else {}
        open_animation(init.get("path", ""), state.get("start") or {})
    else:
        open_path(init.get("path", ""), init.get("state"))
    if not visible_windows():
        channel.send({"cmd": "bye"})
        socket.waitForBytesWritten(1000)
        analysis_gpu.end_trial()
        return 4
    code = app.exec()
    analysis_gpu.end_trial()                             # ended normally: the choice did not crash
    return code
