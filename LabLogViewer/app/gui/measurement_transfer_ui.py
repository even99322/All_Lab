"""Browser-only drag target and background sender for measurement transfer."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QLabel, QTreeWidget
from PySide6.QtCore import QMimeData

from app.core.measurement_transfer import serialize_measurement
from app.core.measurement_transport import send_measurement


MIME_TYPE = "application/x-lablogviewer-measurement-drag"
#: shared drag format of the QEL modules (Lab Control qelcomm/dnd.py)
QEL_MIME = "application/x-qel-data"
logger = logging.getLogger(__name__)


class TransferEvents(QObject):
    received = Signal(str)


class MeasurementList(QTreeWidget):
    """Qt starts startDrag only after QApplication.startDragDistance().

    v2.2.x: the row dragged is the row the mouse was PRESSED on (not the current item), only that one
    row, and the drag carries — besides the file — the shared ``application/x-qel-data`` payload with the
    tags shown here, so Lab Control fills them in. When the file cannot be found the drag still works
    inside LabLogViewer, and ``drag_file_missing`` tells the window (status bar, log).
    """

    #: absolute path of the file that could not be found when a drag started
    drag_file_missing = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active_drag_token: str | None = None
        self.setDragEnabled(True)
        self._pressed_item = None
        #: entry -> tag names shown for it (set by the Browser window)
        self.tags_for_entry = None

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        position = event.position().toPoint() if hasattr(event, "position") else event.pos()
        self._pressed_item = self.itemAt(position)
        super().mousePressEvent(event)

    def startDrag(self, supported_actions) -> None:
        item = self._pressed_item or self.currentItem()
        if item is None or item.data(0, Qt.UserRole) is None:
            return
        entry = item.data(0, Qt.UserRole)
        token = uuid4().hex
        self.active_drag_token = token
        mime = build_drag_mime(entry, token, self.tags_for_entry)
        path = getattr(entry, "absolute_path", None)
        if path and not mime.hasUrls():
            logger.info("drag: file not found, nothing for Lab Control: %s", path)
            self.drag_file_missing.emit(str(path))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)
        self.active_drag_token = None


def file_exists(path) -> bool:
    """Like ``Path.is_file`` but also for Windows paths longer than 260 characters (same as opening)."""
    try:
        from app.core.win_paths import long_path

        return os.path.isfile(long_path(path))
    except (OSError, ValueError, TypeError):
        return False


def build_drag_mime(entry, token: str, tags_for_entry=None) -> QMimeData:
    """The drag data for one Data row.

    * ``application/x-lablogviewer-measurement-drag``: the token (drop target inside LabLogViewer);
    * when the file exists: ``text/uri-list`` (the file, for Lab Control / file manager / e-mail),
      ``text/plain`` (the path) and ``application/x-qel-data`` ``{"items": [{path, name, tags}]}``.
    """
    import json

    mime = QMimeData()
    mime.setData(MIME_TYPE, token.encode("ascii"))
    path = getattr(entry, "absolute_path", None)
    if not path or not file_exists(path):
        return mime
    from PySide6.QtCore import QByteArray, QUrl

    tags: list[str] = []
    if tags_for_entry is not None:
        try:
            tags = [str(t) for t in (tags_for_entry(entry) or [])]
        except Exception:  # noqa: BLE001 - tags are a bonus; the file still goes
            logger.debug("drag: tags unavailable", exc_info=True)
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    mime.setText(str(path))
    item = {"path": str(path), "name": Path(str(path)).name, "tags": tags, "source": "lablogviewer"}
    mime.setData(QEL_MIME, QByteArray(json.dumps({"items": [item]}, ensure_ascii=False).encode("utf-8")))
    return mime


class MeasurementDropTarget(QLabel):
    dropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__("Drop a measurement here to send", parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(32)
        self.setFrameShape(QLabel.StyledPanel)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        token = bytes(event.mimeData().data(MIME_TYPE)).decode("ascii", errors="ignore")
        if token:
            self.dropped.emit(token)
            event.acceptProposedAction()


class MeasurementSendWorker(QThread):
    stage = Signal(str)
    progress = Signal(int, int)
    succeeded = Signal()
    failed = Signal(str)

    def __init__(self, source: str, host: str, port: int,
                 database_name: str | None, folder_name: str | None, parent=None):
        super().__init__(parent)
        self.source = source
        self.host = host
        self.port = port
        self.database_name = database_name
        self.folder_name = folder_name

    def run(self) -> None:
        try:
            self.stage.emit("Preparing measurement...")
            with tempfile.TemporaryDirectory(prefix="lablog-transfer-") as temporary:
                archive = Path(temporary) / "measurement.llvmeasure"
                serialize_measurement(self.source, archive, database_name=self.database_name,
                                      folder_name=self.folder_name)
                self.stage.emit(f"Connecting to {self.host}:{self.port}...")
                send_measurement(self.host, self.port, archive,
                                 lambda done, total: self.progress.emit(done, total))
            self.succeeded.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
