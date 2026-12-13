"""Glass background picture (v1.0.11).

With the liquid glass look a user can pick a picture or GIF (Settings › Appearance). It is copied into the
data folder (never uploaded), cropped to the screen's shape (and once more for a portrait screen), and
drawn over each main window at low opacity (15 % by default) as a click-through layer, like Solara's
SkyWash. Data plots, 2D maps, 3D views and previews are always cut out of that layer, so it never covers
data. With "Show the picture over plots too" the picture is drawn as the bottom layer of each pyqtgraph
plot instead (in its background, under grid, curves, images and colour bars), lined up with the rest of
the window; exported figures are not affected (exporters render the scene, not the view background). GIFs play at most 15 frames a second and
pause while their window is in the background or minimised. Solara does not show the picture (it has
its own sky).
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QImage, QImageReader, QMovie, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from app.solara.skywash import is_document

FOLDER = "backgrounds"
MAX_FPS = 15
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.gif *.webp *.bmp)"


def folder() -> Path:
    from app.core.data_location import data_root

    path = data_root() / FOLDER
    path.mkdir(parents=True, exist_ok=True)
    return path


def import_picture(source: str | Path) -> Path:
    """Copy the picture into the data folder (named by its content) and return the copy."""
    source = Path(source)
    digest = hashlib.sha1(source.read_bytes()).hexdigest()[:16]
    target = folder() / f"background_{digest}{source.suffix.lower()}"
    if not target.exists():
        shutil.copyfile(source, target)
    return target


def first_frame(path: str | Path) -> QImage:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    return reader.read()


def is_animated(path: str | Path) -> bool:
    reader = QImageReader(str(path))
    return reader.supportsAnimation() and reader.imageCount() != 1


def _store():
    try:
        from app.localization.manager import _DEFAULT_STORE
        from app.settings.store import SettingsStore

        return _DEFAULT_STORE if _DEFAULT_STORE is not None else SettingsStore()
    except Exception:
        return None


def _glass_on() -> bool:
    """The liquid glass look is on (the theme manager decides; the light engine when there is none)."""
    try:
        from app.theme import ThemeManager

        manager = ThemeManager._active_managers.get(QApplication.instance())
        if manager is not None:
            return not manager.solara_on
        from app.solara.engine import engine

        return not engine().active
    except Exception:
        return True


def screen_is_portrait(widget: QWidget) -> bool:
    screen = widget.screen()
    if screen is None:
        return False
    geometry = screen.geometry()
    return geometry.height() > geometry.width()


def cover_source(crop: QRectF, target: QSize) -> QRectF:
    """The part of ``crop`` (picture pixels) that fills ``target`` without stretching (centred)."""
    if crop.isEmpty() or target.isEmpty():
        return crop
    want = target.width() / target.height()
    have = crop.width() / crop.height()
    if have > want:                                     # too wide: trim the sides
        width = crop.height() * want
        return QRectF(crop.center().x() - width / 2, crop.top(), width, crop.height())
    height = crop.width() / want                         # too tall: trim top and bottom
    return QRectF(crop.left(), crop.center().y() - height / 2, crop.width(), height)


class BackdropLayer(QWidget):
    """The picture over one main window (click-through; document areas cut out unless allowed)."""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self.setObjectName("glassBackdrop")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._window = window
        self._settings: dict = {}
        self._image = QImage()
        self._movie: QMovie | None = None
        self._clock = QElapsedTimer()
        self._scaled_key = None
        self._scaled = QImage()
        self._documents: list[QWidget] = []
        self._mask_key = None
        self.frames_drawn = 0
        self._raise_timer = QTimer(self)
        self._raise_timer.setSingleShot(True)
        self._raise_timer.timeout.connect(self._to_top)
        self._mask_timer = QTimer(self)
        self._mask_timer.setSingleShot(True)
        self._mask_timer.timeout.connect(self._rebuild_mask)
        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self.reload()

    # -- settings -----------------------------------------------------------------------------
    def _rotated(self, image: QImage) -> QImage:
        """1.1.2: the picture turned as chosen in the crop window (the crops refer to the turned picture)."""
        from app.gui.backdrop_crop import rotated

        return rotated(image, int(self._settings.get("rotation", 0) or 0))

    def reload(self, settings: dict | None = None) -> None:
        if settings is None:
            store = _store()
            settings = store.backdrop() if store is not None and hasattr(store, "backdrop") else {}
        self._settings = dict(settings)
        path = self._settings.get("file") or ""
        if self._movie is not None:
            self._movie.stop()
            self._movie.deleteLater()
            self._movie = None
        self._image = QImage()
        if path and Path(path).is_file():
            if self._settings.get("animate", True) and is_animated(path):
                self._movie = QMovie(path, parent=self)
                self._movie.setCacheMode(QMovie.CacheMode.CacheAll)
                self._movie.frameChanged.connect(self._on_frame)
                self._clock.start()
                self._movie.start()
                self._image = self._rotated(self._movie.currentImage())
            else:
                self._image = self._rotated(first_frame(path))
        self._scaled_key = None
        self._mask_key = None
        self._update_visibility()
        self._rebuild_mask()
        self.update()
        self._update_plots()

    def plots_on(self) -> bool:
        return bool(self._settings.get("plots", False)) and self.isVisible()

    def _update_plots(self) -> None:
        """Plots draw the picture in their own background: repaint them after a change."""
        for view in _plot_views(self._window):
            view.resetCachedContent()                  # pyqtgraph caches its background
            view.viewport().update()

    def active(self) -> bool:
        return not self._image.isNull() and _glass_on()

    def _update_visibility(self) -> None:
        show = self.active()
        self.setVisible(show)
        if show:
            self._to_top()
        self._sync_playback()

    def _sync_playback(self) -> None:
        if self._movie is None:
            return
        window = self._window
        running = self.isVisible() and window.isActiveWindow() and not window.isMinimized()
        self._movie.setPaused(not running)

    def _on_frame(self, _index: int) -> None:
        if self._clock.elapsed() < 1000 / MAX_FPS:        # at most 15 frames a second
            return
        self._clock.restart()
        self._image = self._rotated(self._movie.currentImage())
        self._scaled_key = None
        self.update()
        if self._settings.get("plots", False):
            self._update_plots()

    # -- geometry, stacking, mask ---------------------------------------------------------------
    def eventFilter(self, obj: QObject, event) -> bool:  # noqa: N802 - Qt API spelling
        window = getattr(self, "_window", None)
        if window is None:                                  # being torn down
            return False
        kind = event.type()
        if obj is window:
            if kind == QEvent.Type.Resize:
                self.setGeometry(self._window.rect())
                self._invalidate_mask()
                if self._settings.get("plots", False):
                    self._update_plots()                   # the picture was rescaled
            elif kind in (QEvent.Type.ChildAdded, QEvent.Type.LayoutRequest):
                self._raise_timer.start(0)
                self._invalidate_mask()
            elif kind in (QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate,
                          QEvent.Type.WindowStateChange, QEvent.Type.Show, QEvent.Type.Hide):
                self._sync_playback()
            elif kind == QEvent.Type.ScreenChangeInternal:
                self._scaled_key = None
                self.update()
        elif kind in (QEvent.Type.Move, QEvent.Type.Resize) and self._settings.get("plots", False) \
                and getattr(obj, "resetCachedContent", None) is not None:
            obj.resetCachedContent()                   # a plot moved: its part of the picture changed
            self._invalidate_mask()
        elif kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self._invalidate_mask()
        return False

    def _to_top(self) -> None:
        self.raise_()
        for name in ("solaraSweep",):
            overlay = self._window.findChild(QWidget, name)
            if overlay is not None and overlay.isVisible():
                overlay.raise_()

    def _invalidate_mask(self) -> None:
        self._mask_timer.start(30)

    def _rebuild_mask(self) -> None:
        found = [w for w in self._window.findChildren(QWidget) if w is not self and is_document(w)]
        for widget in found:
            if widget not in self._documents:
                widget.installEventFilter(self)
        self._documents = found
        rects = []
        for widget in found:
            if widget.isVisibleTo(self._window):
                rects.append(QRect(widget.mapTo(self._window, widget.rect().topLeft()), widget.size()))
        key = (self.width(), self.height(), tuple(r.getRect() for r in rects))
        if key == self._mask_key:
            return
        self._mask_key = key
        region = QRegion(self.rect())
        for rect in rects:
            region = region.subtracted(QRegion(rect))
        self.setMask(region)

    # -- painting -------------------------------------------------------------------------------
    def crop_rect(self) -> QRectF:
        """The chosen part of the picture, in picture pixels (the portrait crop on a portrait screen)."""
        crop = self._settings.get("crop")
        if screen_is_portrait(self._window) and self._settings.get("portrait_crop"):
            crop = self._settings["portrait_crop"]
        w, h = self._image.width(), self._image.height()
        if not crop:
            return QRectF(0, 0, w, h)
        x, y, cw, ch = crop
        return QRectF(x * w, y * h, cw * w, ch * h)

    def scaled_image(self) -> QImage:
        """The picture at the window's size (cached until the size, frame or crop changes)."""
        if self._image.isNull():
            return QImage()
        size = self._window.size()
        key = (size.width(), size.height(), self._image.cacheKey(), self.crop_rect().getRect())
        if key != self._scaled_key:
            source = cover_source(self.crop_rect(), size).toAlignedRect()
            part = self._image.copy(source)
            self._scaled = part.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
            self._scaled_key = key
        return self._scaled

    def opacity(self) -> float:
        return float(self._settings.get("opacity", 0.15))

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API spelling
        image = self.scaled_image()
        if image.isNull():
            return
        painter = QPainter(self)
        painter.setOpacity(self.opacity())
        painter.drawImage(0, 0, image)
        painter.end()
        self.frames_drawn += 1


def _plot_views(window: QWidget) -> list:
    try:
        import pyqtgraph as pg
    except Exception:
        return []
    return window.findChildren(pg.GraphicsView)


def paint_plot_background(view, painter: QPainter) -> None:
    """Bottom layer of a pyqtgraph plot: the window's picture under everything the plot draws."""
    window = view.window()
    layer = layer_for(window) if window is not None else None
    if layer is None or not layer.plots_on():
        return
    image = layer.scaled_image()
    if image.isNull():
        return
    viewport = view.viewport()
    origin = viewport.mapTo(window, QPoint(0, 0))
    painter.save()
    painter.resetTransform()                               # viewport pixels, lined up with the window
    painter.setOpacity(layer.opacity())
    painter.drawImage(QPoint(0, 0), image, QRect(origin, viewport.size()))
    painter.restore()


def install_plot_background() -> None:
    """pyqtgraph views paint the picture right after their own background colour (once per process)."""
    try:
        import pyqtgraph as pg
        from PySide6.QtWidgets import QGraphicsView
    except Exception:
        return
    if getattr(pg.GraphicsView, "_lv_backdrop", False):
        return

    def drawBackground(self, painter, rect):  # noqa: N802 - Qt API spelling
        QGraphicsView.drawBackground(self, painter, rect)
        try:
            paint_plot_background(self, painter)
        except Exception:
            pass

    pg.GraphicsView.drawBackground = drawBackground
    pg.GraphicsView._lv_backdrop = True


def layer_for(window: QWidget) -> BackdropLayer | None:
    return window.findChild(BackdropLayer, "glassBackdrop")


def ensure_layer(window: QWidget) -> BackdropLayer | None:
    """A layer on ``window`` when a picture is set (main windows only)."""
    if not window.inherits("QMainWindow") or window.property("solaraNoSky"):
        return None
    layer = layer_for(window)
    if layer is None:
        store = _store()
        settings = store.backdrop() if store is not None and hasattr(store, "backdrop") else {}
        if not settings.get("file"):
            return None
        layer = BackdropLayer(window)
    return layer


def refresh_all(settings: dict | None = None) -> None:
    """After a change in Settings or a style switch: every main window follows."""
    app = QApplication.instance()
    if app is None:
        return
    for window in app.topLevelWidgets():
        if not window.inherits("QMainWindow"):
            continue
        layer = layer_for(window)
        if layer is None and window.isVisible():
            layer = ensure_layer(window)
            if layer is None:
                continue
            if settings is not None:
                layer.reload(settings)
            continue
        if layer is not None:
            layer.reload(settings)
