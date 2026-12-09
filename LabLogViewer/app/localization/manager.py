"""Runtime localization for existing and dynamically-created Qt widgets."""

from __future__ import annotations

import weakref

from PySide6.QtCore import QObject, QEvent, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QMenu, QPlainTextEdit, QTableWidget, QTextEdit,
    QDoubleSpinBox, QSpinBox, QTabWidget, QTreeWidget, QWidget,
)

import re

from app.localization.catalogs import CATALOGS
from app.localization.terminology import SCIENTIFIC_TERMS
from app.localization.ui_strings import PATTERNS, UI
from app.settings.store import SettingsStore
from app.localization.zh_source import has_chinese, zh_to_en


_DEFAULT_STORE = None
_DEFAULT_MANAGER = None
_ACTIVE = None               # the manager installed on the application
KEEP_LANGUAGE = "_lv_keep_language"     # v1.1.0: a widget whose texts are never translated (shown as written)


def keep_language(widget) -> None:
    """Show this widget and everything in it exactly as written, in whatever language the interface is."""
    from PySide6.QtWidgets import QWidget as _Widget

    widget.setProperty(KEEP_LANGUAGE, True)
    for child in widget.findChildren(_Widget):
        child.setProperty(KEEP_LANGUAGE, True)


_BYPASS = [False]            # True while the manager itself sets texts (keeps the English source)


def _compile_patterns():
    compiled = []
    # most specific first: "LabLogViewer v{} — Database Browser" before "LabLogViewer v{}"
    for english, chinese in sorted(PATTERNS, key=lambda pair: -len(pair[0].replace("{}", ""))):
        parts = english.split("{}")
        regex = "^" + "(.*?)".join(re.escape(part) for part in parts) + "$"
        compiled.append((re.compile(regex, re.DOTALL), chinese, parts[0][:6]))
    return compiled


_PATTERNS = _compile_patterns()
_UI_REVERSE = {chinese: english for english, chinese in UI.items()}


def translate_text(text: str, language: str) -> str:
    """English interface text -> ``language`` (catalogue, UI strings, then patterns)."""
    if not text or language == "en" or text in SCIENTIFIC_TERMS:
        return text
    manager = _DEFAULT_MANAGER
    if manager is not None:
        key = manager._source_by_english.get(text)
        if key is not None:
            return CATALOGS.get(language, {}).get(key, text)
    elif text in _EN_KEYS:
        return CATALOGS.get(language, {}).get(_EN_KEYS[text], text)
    if text in UI:
        return UI[text]
    stripped = text.strip()
    if stripped != text and stripped in UI:
        return text.replace(stripped, UI[stripped])
    cached = _PATTERN_CACHE.get((text, language))
    if cached is not None:
        return cached
    result = text
    for regex, chinese, prefix in _PATTERNS:
        if prefix and not text.startswith(prefix):
            continue
        match = regex.match(text)
        if match and "\n" in text and "\n" not in chinese:
            match = None                                  # v1.0.11: a one-line pattern on several lines
            break
        if match:
            values = [translate_text(v, language) if v in UI else v for v in match.groups()]
            try:
                result = chinese.format(*values)
            except (IndexError, KeyError):
                result = text
            break
    if result == text and "\n" in text:                  # v1.0.11: several messages, one per line
        result = "\n".join(translate_text(line, language) for line in text.split("\n"))
    if len(_PATTERN_CACHE) > 20000:
        _PATTERN_CACHE.clear()
    _PATTERN_CACHE[(text, language)] = result
    return result


_PATTERN_CACHE: dict[tuple[str, str], str] = {}


_EN_KEYS = {value: key for key, value in CATALOGS["en"].items()}


class LocalizationManager(QObject):
    language_changed = Signal(str)

    def __init__(self, store: SettingsStore | None = None, parent=None):
        super().__init__(parent)
        self.store = store or SettingsStore()
        self._language = self.store.language()
        self._bound: weakref.WeakSet[QWidget] = weakref.WeakSet()
        self._source_by_english = {value: key for key, value in CATALOGS["en"].items()}
        self._source_by_chinese = {value: key for key, value in CATALOGS["zh_TW"].items()}

    @property
    def language(self) -> str:
        return self._language

    def text(self, key: str, **values) -> str:
        template = CATALOGS.get(self._language, CATALOGS["en"]).get(
            key, CATALOGS["en"].get(key, key)
        )
        return template.format(**values) if values else template

    def set_language(self, language: str) -> None:
        if language not in CATALOGS:
            raise ValueError(f"Unsupported language: {language}")
        if language == self._language:
            return
        self.store.set_language(language)
        self._language = language
        from shiboken6 import isValid

        for widget in tuple(self._bound):
            if widget is None or not isValid(widget):          # closed and deleted windows
                self._bound.discard(widget)
                continue
            self.retranslate_tree(widget)
        self.language_changed.emit(language)

    def install(self, app) -> None:
        global _ACTIVE
        _ACTIVE = self
        app.installEventFilter(self)
        for widget in app.topLevelWidgets():
            self.bind(widget)

    def bind(self, widget: QWidget) -> None:
        self._bound.add(widget)
        self.retranslate_tree(widget)

    def eventFilter(self, watched: QObject, event) -> bool:  # noqa: N802 - Qt API spelling
        if _ACTIVE is not self:
            return False             # only the installed localizer translates (an old one left behind does not)
        kind = event.type()
        if kind == QEvent.Type.Show and isinstance(watched, QWidget):
            if watched.isWindow() or isinstance(watched, QMenu):
                self.bind(watched)
        elif kind == QEvent.Type.Paint and isinstance(watched, QComboBox) and not watched.isEditable() \
                and (self._language != "en" or has_chinese(watched.currentText())):   # v1.1.0: Chinese items in English
            _install_popup_translation(watched)
            return _paint_translated_combo(watched, self)
        return False

    def _translated(self, source: str) -> str:
        if source in SCIENTIFIC_TERMS:
            return source
        if self._language == "en" and has_chinese(source):       # v1.1.0: texts written in Chinese in the code
            return zh_to_en(source)
        key = self._source_by_english.get(source) or self._source_by_chinese.get(source)
        if key is not None:
            return CATALOGS[self._language].get(key, source)
        if source in _UI_REVERSE:
            source = _UI_REVERSE[source]
        return translate_text(source, self._language)

    def _source(self, obj, property_name: str, current: str) -> str:
        source = obj.property(property_name)
        if source is None:
            obj.setProperty(property_name, current)
            return current
        source = str(source)
        # the text on screen may be the source's translation in the previous language
        displayed = {source, self._translated(source)}
        for language in CATALOGS:
            key = self._source_by_english.get(source)
            displayed.add(CATALOGS[language].get(key, source) if key else translate_text(source, language))
        if current not in displayed:
            obj.setProperty(property_name, current)
            return current
        return source

    def _translate_action(self, action: QAction) -> None:
        source = self._source(action, "_lv_source_text", action.text())
        action.setText(self._translated(source))
        tooltip = action.toolTip()
        if tooltip:
            source_tip = self._source(action, "_lv_source_tooltip", tooltip)
            action.setToolTip(self._translated(source_tip))

    def _translate_widget(self, widget: QWidget) -> None:
        if widget.property(KEEP_LANGUAGE):       # v1.1.0: texts in a chosen language (the tutorial's)
            return
        if isinstance(widget, QComboBox):
            # Drop-down items keep their text (code reads it); they are translated where drawn.
            widget.update()
        if isinstance(widget, QTabWidget):
            sources = getattr(widget, "_lv_tab_sources", None)
            if sources is None:
                sources = [widget.tabText(index) for index in range(widget.count())]
            elif len(sources) < widget.count():
                sources.extend(widget.tabText(index) for index in range(len(sources), widget.count()))
            widget._lv_tab_sources = sources
            for index, source in enumerate(sources[:widget.count()]):
                widget.setTabText(index, self._translated(str(source)))
        if isinstance(widget, (QTreeWidget, QTableWidget)):
            header = widget.headerItem() if isinstance(widget, QTreeWidget) else None
            count = header.columnCount() if header is not None else widget.columnCount()
            sources = getattr(widget, "_lv_header_sources", None)
            if sources is None:
                sources = []
                for index in range(count):
                    item = widget.horizontalHeaderItem(index) if header is None else None
                    sources.append(header.text(index) if header is not None else item.text() if item else "")
            elif len(sources) < count:
                for index in range(len(sources), count):
                    item = widget.horizontalHeaderItem(index) if header is None else None
                    sources.append(header.text(index) if header is not None else item.text() if item else "")
            widget._lv_header_sources = sources
            for index, source in enumerate(sources[:count]):
                if header is not None:
                    header.setText(index, self._translated(str(source)))
                elif widget.horizontalHeaderItem(index) is not None:
                    widget.horizontalHeaderItem(index).setText(self._translated(str(source)))
        elif isinstance(widget, QAbstractButton) and not bool(widget.property("_lv_content_value")):
            source = self._source(widget, "_lv_source_text", widget.text())
            widget.setText(self._translated(source))
        elif isinstance(widget, QLabel):
            source = self._source(widget, "_lv_source_text", widget.text())
            widget.setText(self._translated(source))
        if isinstance(widget, QGroupBox):
            source = self._source(widget, "_lv_source_title", widget.title())
            widget.setTitle(self._translated(source))
        if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            _english_spin_texts(widget, self._language == "en")   # v1.1.0: Chinese suffix / special text
        if isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)) and widget.placeholderText():
            source = self._source(widget, "_lv_source_placeholder", widget.placeholderText())
            widget.setPlaceholderText(self._translated(source))
        tooltip = widget.toolTip()
        if tooltip:
            source_tip = self._source(widget, "_lv_source_tooltip", tooltip)
            widget.setToolTip(self._translated(source_tip))
        if widget.isWindow() and widget.windowTitle():
            source = self._source(widget, "_lv_source_window_title", widget.windowTitle())
            widget.setWindowTitle(self._translated(source))
        for action in widget.actions():
            self._translate_action(action)

    def retranslate_tree(self, root: QWidget) -> None:
        _BYPASS[0] = True
        try:
            self._translate_widget(root)
            for child in root.findChildren(QWidget):
                self._translate_widget(child)
            for action in root.findChildren(QAction):
                self._translate_action(action)
        finally:
            _BYPASS[0] = False


_POPUP_DELEGATES = {"QComboMenuDelegate", "QComboBoxDelegate", "QItemDelegate", "QStyledItemDelegate"}


def _install_popup_translation(combo: QComboBox) -> None:
    """v1.0.5: the open drop-down list shows translated items too (the item text itself stays English).

    Only Qt's own combo delegates are replaced; a combo with its own delegate keeps it."""
    if combo.property("_lv_popup_translated"):
        return
    combo.setProperty("_lv_popup_translated", True)
    view = combo.view()
    current = view.itemDelegate()
    if current is not None and current.metaObject().className() not in _POPUP_DELEGATES:
        return
    view.setItemDelegate(_TranslatingPopupDelegate(view))


def _make_popup_delegate_class():
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QStyle, QStyledItemDelegate

    class TranslatingPopupDelegate(QStyledItemDelegate):
        @staticmethod
        def _separator(index) -> bool:
            return index.data(Qt.ItemDataRole.AccessibleDescriptionRole) == "separator"

        def initStyleOption(self, option, index) -> None:  # noqa: N802 - Qt API
            super().initStyleOption(option, index)
            if option.text:
                option.text = translate_for_display(option.text)

        def paint(self, painter, option, index) -> None:
            if self._separator(index):
                rect = option.rect
                painter.save()
                painter.setPen(option.palette.color(option.palette.ColorRole.Mid))
                y = rect.center().y()
                painter.drawLine(rect.left() + 4, y, rect.right() - 4, y)
                painter.restore()
                return
            super().paint(painter, option, index)

        def sizeHint(self, option, index):  # noqa: N802 - Qt API
            if self._separator(index):
                return QSize(10, 7)
            size = super().sizeHint(option, index)
            style = option.widget.style() if option.widget is not None else None
            if style is not None:
                size.setHeight(max(size.height(), style.pixelMetric(QStyle.PixelMetric.PM_SmallIconSize) + 6))
            return size

    return TranslatingPopupDelegate


class _LazyDelegate:
    cls = None

    def __call__(self, parent):
        if _LazyDelegate.cls is None:
            _LazyDelegate.cls = _make_popup_delegate_class()
        return _LazyDelegate.cls(parent)


_TranslatingPopupDelegate = _LazyDelegate()


def _paint_translated_combo(combo: QComboBox, manager) -> bool:
    """Draw a closed drop-down with its current item translated (the item text itself stays English)."""
    from PySide6.QtWidgets import QStyle, QStyleOptionComboBox, QStylePainter

    option = QStyleOptionComboBox()
    combo.initStyleOption(option)
    translated = manager._translated(option.currentText)
    if translated == option.currentText:
        return False
    option.currentText = translated
    painter = QStylePainter(combo)
    try:                                                   # Solara: the well this event would have got
        from app.solara.style import paint_underlay

        paint_underlay(combo, painter)
    except Exception:
        pass
    painter.setPen(combo.palette().color(combo.foregroundRole()))
    painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
    painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)
    painter.end()
    return True


def translate_for_display(text: str) -> str:
    manager = _ACTIVE or _DEFAULT_MANAGER
    if manager is None or manager.language == "en":
        return zh_to_en(text) if manager is not None and has_chinese(text) else text
    return manager._translated(text)


# -- texts set after a window is shown ---------------------------------------------------------
_PATCHED = [False]


def ask_before_replacing(save_dialog, args: list, kwargs: dict):
    """Run a getSaveFileName with the system's "Replace?" off and ask Overwrite / Keep Both / Cancel."""
    from PySide6.QtWidgets import QFileDialog

    from app.gui.save_target import confirm_save

    args = list(args)
    if len(args) > 5:
        args[5] = args[5] | QFileDialog.Option.DontConfirmOverwrite
    else:
        kwargs = dict(kwargs)
        kwargs["options"] = kwargs.get("options", QFileDialog.Option(0)) | QFileDialog.Option.DontConfirmOverwrite
    path, selected = save_dialog(*args, **kwargs)
    parent = args[0] if args else kwargs.get("parent")
    return confirm_save(parent, path, selected), selected


def install_dynamic_translation() -> None:
    """Translate texts that code sets while windows are open (status, dialogs, labels ...).

    Each widget keeps the English text as its source, so switching the language
    back restores English.
    """
    if _PATCHED[0]:
        return
    _PATCHED[0] = True
    from PySide6.QtWidgets import (
        QFileDialog, QInputDialog, QMessageBox, QStatusBar, QTreeWidget as _Tree,
    )

    def text_setter(cls, name, prop):
        original = getattr(cls, name)

        def setter(self, text, *args):
            if _BYPASS[0] or not isinstance(text, str) or self.property(KEEP_LANGUAGE):
                return original(self, text, *args)
            self.setProperty(prop, text)
            return original(self, translate_for_display(text), *args)

        setattr(cls, name, setter)

    text_setter(QLabel, "setText", "_lv_source_text")
    text_setter(QAbstractButton, "setText", "_lv_source_text")
    text_setter(QGroupBox, "setTitle", "_lv_source_title")
    text_setter(QWidget, "setToolTip", "_lv_source_tooltip")
    text_setter(QWidget, "setWindowTitle", "_lv_source_window_title")
    text_setter(QLineEdit, "setPlaceholderText", "_lv_source_placeholder")
    text_setter(QAction, "setText", "_lv_source_text")
    text_setter(QAction, "setToolTip", "_lv_source_tooltip")

    show_message = QStatusBar.showMessage

    def status(self, text, *args):
        return show_message(self, translate_for_display(text) if isinstance(text, str) else text, *args)

    QStatusBar.showMessage = status

    headers = _Tree.setHeaderLabels

    def header_labels(self, labels):
        labels = list(labels)
        if not _BYPASS[0]:
            self._lv_header_sources = labels
        return headers(self, [translate_for_display(str(label)) for label in labels])

    _Tree.setHeaderLabels = header_labels
    # Table headers are not translated here: data tables show channel names.
    _install_english_for_chinese_texts()

    for name in ("information", "warning", "critical", "question"):
        original = getattr(QMessageBox, name)

        def box(*args, _original=original, **kwargs):
            args = list(args)
            # (parent, title, text, ...)
            for index in (1, 2):
                if index < len(args) and isinstance(args[index], str):
                    args[index] = translate_for_display(args[index])
            return _original(*args, **kwargs)

        setattr(QMessageBox, name, staticmethod(box))
    for cls, name, positions in ((QMessageBox, "setText", (0,)), (QMessageBox, "setInformativeText", (0,))):
        original = getattr(cls, name)

        def method(self, *args, _original=original):
            if not self.property(KEEP_LANGUAGE):
                args = [translate_for_display(a) if isinstance(a, str) else a for a in args]
            return _original(self, *args)

        setattr(cls, name, method)
    for cls, name in ((QInputDialog, "getText"), (QInputDialog, "getItem"), (QInputDialog, "getInt"),
                      (QInputDialog, "getDouble"), (QFileDialog, "getOpenFileName"), (QFileDialog, "getSaveFileName"),
                      (QFileDialog, "getExistingDirectory"), (QFileDialog, "getOpenFileNames")):
        original = getattr(cls, name)

        def dialog(*args, _original=original, _labels=(1, 2) if cls is QInputDialog else (1,), **kwargs):
            args = list(args)
            for index in _labels:
                if index < len(args) and isinstance(args[index], str):
                    args[index] = translate_for_display(args[index])
            if _original.__name__ != "getSaveFileName":
                return _original(*args, **kwargs)
            return ask_before_replacing(_original, args, kwargs)

        setattr(cls, name, staticmethod(dialog))


def _english_spin_texts(spin, english: bool) -> None:
    """English: show a Chinese suffix / prefix / special text in English (the Chinese is kept as its source)."""
    for getter, setter in (("suffix", "setSuffix"), ("prefix", "setPrefix"), ("specialValueText", "setSpecialValueText")):
        key = f"_lv_source_{getter}"
        source = spin.property(key)
        text = getattr(spin, getter)()
        if english and has_chinese(text):
            spin.setProperty(key, text)
            getattr(spin, setter)(zh_to_en(text))
        elif not english and source is not None and text == zh_to_en(str(source)):
            getattr(spin, setter)(str(source))


def _english_mode() -> bool:
    manager = _ACTIVE or _DEFAULT_MANAGER
    return manager is not None and manager.language == "en"


def _install_english_for_chinese_texts() -> None:
    """v1.1.0: in the English interface, texts the code wrote in Chinese outside Qt's own setters are shown in
    English too: plot text (titles, axes, legends), table cells and their tips, and tabs added later.

    Only Chinese -> English in English mode; nothing changes in the Chinese interface or for English text.
    """
    from PySide6.QtWidgets import QTabWidget, QTableWidget

    def english(text):
        return zh_to_en(text) if isinstance(text, str) and _english_mode() and has_chinese(text) else text

    try:
        from matplotlib.text import Text

        draw_text = Text.draw

        def draw(self, renderer, *args, **kwargs):
            source = self.get_text()
            shown = english(source)
            if shown == source:
                return draw_text(self, renderer, *args, **kwargs)
            self._text = shown
            try:
                return draw_text(self, renderer, *args, **kwargs)
            finally:
                self._text = source

        Text.draw = draw
    except Exception:  # noqa: BLE001 - matplotlib missing: nothing to draw
        pass

    set_item = QTableWidget.setItem

    def table_item(self, row, column, item):
        if item is not None and _english_mode() and self.property("lv_translate_cells"):
            text = item.text()
            if has_chinese(text):
                item.setText(english(text))
            tip = item.toolTip()
            if has_chinese(tip):
                item.setToolTip(english(tip))
        return set_item(self, row, column, item)

    QTableWidget.setItem = table_item          # only tables marked "lv_translate_cells" (analysis results)
    add_tab, insert_tab = QTabWidget.addTab, QTabWidget.insertTab

    def tab_added(self, widget, *args):
        args = [english(a) if isinstance(a, str) else a for a in args]
        return add_tab(self, widget, *args)

    def tab_inserted(self, index, widget, *args):
        args = [english(a) if isinstance(a, str) else a for a in args]
        return insert_tab(self, index, widget, *args)

    QTabWidget.addTab, QTabWidget.insertTab = tab_added, tab_inserted
    # Spin-box suffix / prefix / special text are translated when their window is shown (_translate_widget):
    # replacing those setters on Qt's classes is not safe (Qt returned NULL from them in tests).


def get_localization_manager(store: SettingsStore | None = None) -> LocalizationManager:
    global _DEFAULT_MANAGER, _DEFAULT_STORE
    if store is not None:
        return LocalizationManager(store)
    if _DEFAULT_MANAGER is None:
        _DEFAULT_STORE = SettingsStore()
        _DEFAULT_MANAGER = LocalizationManager(_DEFAULT_STORE)
    return _DEFAULT_MANAGER


def initialize_localization(app, store: SettingsStore | None = None) -> LocalizationManager:
    manager = get_localization_manager(store)
    manager.install(app)
    install_dynamic_translation()
    return manager
