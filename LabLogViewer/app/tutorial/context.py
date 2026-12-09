"""What the parts of the tutorial share: the home window, the teaching data, the windows opened on it."""

from __future__ import annotations

from pathlib import Path

from app.tutorial import data


class Context:
    def __init__(self, browser, lang: str, root):
        self.browser = browser
        self.lang = lang
        self.root = Path(root)
        self.state: dict = {}
        self.links: list = []                       # (signal, slot) disconnected when the tutorial ends

    @property
    def folder(self) -> str:
        return data.folder_name(self.lang)

    def connect(self, signal, slot) -> None:
        signal.connect(slot)
        self.links.append((signal, slot))

    def disconnect_all(self) -> None:
        for signal, slot in self.links:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self.links = []

    # -- files ------------------------------------------------------------------------------------------
    def path(self, stem: str) -> Path:
        return self.root / self.folder / f"{stem}.hdf5"

    @property
    def debg_path(self) -> Path:
        return self.path(f"{data.SWEEP}_debg")

    def entry_named(self, stem: str):
        result = self.browser.scan_result
        return next((e for e in (result.entries if result else []) if Path(e.absolute_path).stem == stem), None)

    def ensure_debg(self) -> Path:
        """The de-backgrounded sweep (made here when a part is played on its own)."""
        if not self.debg_path.is_file():
            from app.core.debackground import process_debackground

            process_debackground(self.path(data.SWEEP), self.path(data.BACKGROUND), "VNA - S21", self.debg_path)
            self.browser.reload_database()
        return self.debg_path

    # -- windows ----------------------------------------------------------------------------------------
    def viewers(self) -> list:
        out = []
        for viewer in list(getattr(self.browser, "_viewers", [])):
            try:
                if viewer.isVisible():
                    out.append(viewer)
            except RuntimeError:
                pass
        return out

    def viewer(self):
        """The Viewer of the de-backgrounded sweep (the newest one)."""
        for viewer in reversed(self.viewers()):
            path = str(getattr(getattr(viewer, "experiment", None), "source_path", "") or "")
            if path and Path(path).stem == self.debg_path.stem and data.is_tutorial(path):
                return viewer
        return None

    def ensure_viewer(self):
        viewer = self.viewer()
        if viewer is None:
            viewer = self.browser._open_viewer_for_path(str(self.ensure_debg()))
        return viewer

    def remote_host(self, block: str):
        """The analysis process holding the fitting / 3D window, when that window is not in this process."""
        viewer = self.viewer()
        if viewer is None:
            return None
        try:
            remote = viewer._fitting_in_child() if block == "fitting" else not viewer._three_d_in_process()
        except Exception:  # noqa: BLE001
            return None
        return viewer._three_d_host() if remote else None

    def close_windows(self) -> None:
        """Every window opened on the teaching data closes with the tutorial (the fitting and 3D windows too,
        in this process or in the analysis process)."""
        box = getattr(self.browser, "_debackground_dialog", None)
        try:
            if box is not None and box.isVisible() and data.is_tutorial(str(box.target_path or "")):
                box.close()
        except RuntimeError:
            pass
        for viewer in self.viewers():
            path = str(getattr(getattr(viewer, "experiment", None), "source_path", "") or "")
            if data.is_tutorial(path):
                windows = list(getattr(viewer, "_yig_fitting_windows", {}).values())
                windows.append(getattr(viewer, "_three_d_window", None))
                for child in windows:
                    try:
                        if child is not None:
                            child.close()
                    except RuntimeError:
                        pass
                host = getattr(viewer, "_three_d_process", None)
                if host is not None and host.is_running():
                    host.shutdown()                      # the analysis process of this Viewer: its windows go
                viewer.close()
