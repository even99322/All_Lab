"""Modeless general application settings."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from shiboken6 import isValid
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QRadioButton,
    QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from app import __version__
from app.core import data_location
from app.localization import LocalizationManager, get_localization_manager
from app.settings.debug_info import DebugPage
from app.settings.nav import PAGES as PAGE_NAMES
from app.theme import ThemeManager, get_theme_manager


ICON_PX = 96          # icon pictures in Settings (the buttons are 12 px larger)


class SettingsDialog(QDialog):
    PAGES = ("general", "appearance", "personal", "pet", "three_d", "shortcuts", "debug", "about")

    PAGES = PAGE_NAMES

    def __init__(self, localizer: LocalizationManager | None = None, parent=None,
                 theme_manager: ThemeManager | None = None):
        super().__init__(parent)
        self.localizer = localizer or get_localization_manager()
        self.theme_manager = theme_manager or get_theme_manager()
        self.setWindowTitle(self.localizer.text("settings.title"))
        self.setMinimumSize(780, 610)
        self.resize(940, 710)
        root = QHBoxLayout(self)
        root.setContentsMargins(18, 4, 18, 18)
        root.setSpacing(18)

        # -- left column: search and navigation (stays put while pages change) ----------------------
        self.nav_panel = QFrame()
        self.nav_panel.setObjectName("settingsNavPanel")
        self.nav_panel.setFixedWidth(204)
        nav_layout = QVBoxLayout(self.nav_panel)
        nav_layout.setContentsMargins(10, 12, 10, 12)
        nav_layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("settingsSearch")
        self.search.setPlaceholderText("Search settings")
        self.search.setClearButtonEnabled(True)
        nav_layout.addWidget(self.search)
        self.sections = QListWidget()                      # the category / page list (and search results)
        self.sections.setObjectName("settingsNav")
        self.sections.setFixedWidth(184)
        self.sections.setFrameShape(QFrame.Shape.NoFrame)
        self.sections.setIconSize(QSize(18, 18))
        self.sections.setUniformItemSizes(False)
        self.sections.setWordWrap(False)
        self.sections.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.sections.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        from app.settings.nav import IndentDelegate

        self._nav_delegate = IndentDelegate(self.sections)
        self.sections.setItemDelegate(self._nav_delegate)     # page rows indented under their category
        nav_layout.addWidget(self.sections, 1)
        root.addWidget(self.nav_panel)

        # -- right column: one page at a time, each with its own scroll area -------------------------
        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        self._page_widgets: dict[str, QWidget] = {}
        self._page_scrolls: dict[str, QScrollArea] = {}
        self._build_pages()
        self._tidy_forms()
        self._fill_nav()
        self.sections.currentRowChanged.connect(self._nav_row_changed)
        self.sections.itemActivated.connect(self._result_activated)
        self.sections.itemClicked.connect(self._result_activated)
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self._search_enter)
        self.show_page("appearance")

        self.english.setChecked(self.localizer.language == "en")
        self.traditional_chinese.setChecked(self.localizer.language == "zh_TW")
        self.english.toggled.connect(self._english_toggled)
        self.traditional_chinese.toggled.connect(self._chinese_toggled)
        self.style_combo.currentIndexChanged.connect(self._style_selected)
        self.shade_combo.currentIndexChanged.connect(self._shade_selected)
        if self.theme_manager is not None:
            self.theme_manager.mode_changed.connect(self._sync_appearance)
            self.theme_manager.theme_changed.connect(
                lambda _theme: None if self.search.text().strip() else self._fill_nav())   # icon colours
            self._sync_appearance(self.theme_manager.mode)
        else:
            for combo in (self.style_combo, self.shade_combo):
                combo.setEnabled(False)
        self.localizer.language_changed.connect(self._retranslate)
        self.localizer.bind(self)
        self._retranslate(self.localizer.language)

    # -- pages --------------------------------------------------------------------------------------
    def _page_frame(self, name: str, title: str, description: str) -> QVBoxLayout:
        """Page name, one sentence on what it covers, then its sections (each page scrolls by itself)."""
        content = QWidget()
        content.setObjectName(f"settingsPage_{name}")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 8, 12, 16)
        layout.setSpacing(14)
        heading = QLabel(title)
        heading.setObjectName("settingsPageTitle")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 5)
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)
        about = QLabel(description)
        about.setObjectName("settingsPageDescription")
        about.setWordWrap(True)
        layout.addWidget(about)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(content)
        if name != "personal":                                # the colour editor may scroll sideways
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pages.addWidget(area)
        self._page_widgets[name] = content
        self._page_scrolls[name] = area
        return layout

    @staticmethod
    def _note(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setObjectName("settingsNote")
        return label

    def _tidy_forms(self) -> None:
        """v1.1.0: notes take the whole field width so wrapped text gets its full height.

        On macOS a QFormLayout keeps every field at its size hint, so a wrapped note was laid out narrower
        than the height it was given and its first and last lines were cut off (longer English text showed
        it most). Combo boxes keep their natural width; wrapped labels grow sideways.
        """
        for form in self.findChildren(QFormLayout):
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
                widget = item.widget() if item is not None else None
                if isinstance(widget, QLabel) and widget.wordWrap():
                    policy = widget.sizePolicy()
                    policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
                    policy.setHeightForWidth(True)
                    widget.setSizePolicy(policy)

    def _show_row(self, widget: QWidget, shown: bool) -> None:
        """Show or hide a widget; inside a form the whole row goes, so no gap is left (v1.1.0)."""
        parent = widget.parentWidget()
        form = parent.layout() if parent is not None else None
        if isinstance(form, QFormLayout):
            index = form.indexOf(widget)
            if index >= 0:
                row, _role = form.getItemPosition(index)
                if row >= 0:
                    form.setRowVisible(row, shown)
                    return
        widget.setVisible(shown)

    def _build_pages(self) -> None:
        # Workspace › Appearance & Language
        layout = self._page_frame("appearance", "Appearance & Language",
                                  "How every LabLogViewer window looks: Solara light or liquid glass, plots, "
                                  "icons and the interface language.")
        self._build_appearance_page(layout)
        # Workspace › Files & Storage
        layout = self._page_frame("files", "Files & Storage",
                                  "Where LabLogViewer keeps its records, where Tag search looks, and local copies.")
        layout.addWidget(self._build_data_folder_group())
        layout.addWidget(self._build_tag_root_group())
        refresh = QGroupBox("Refresh and local copies")
        refresh_layout = QVBoxLayout(refresh)
        refresh_layout.addLayout(self._build_auto_refresh_row())
        refresh_layout.addLayout(self._build_net_cache_row())
        layout.addWidget(refresh)
        layout.addStretch(1)
        # Workspace › Personalization (colours only with liquid glass; icons with both styles)
        layout = self._page_frame("personal", "Personalization",
                                  "Your own interface colours (liquid glass) and icon pictures (both styles).")
        from app.gui.personal_page import PersonalPage

        self.personal_note = self._note("Solara is on: the interface colours come from the light. Your colours "
                                        "here are used when the style is Off (Liquid Glass).")
        layout.addWidget(self.personal_note)
        self.personal_page = PersonalPage(self.localizer, self.theme_manager, self)
        self.personal_page.setMinimumHeight(520)
        layout.addWidget(self.personal_page, 1)
        # Workspace › Keyboard shortcuts
        layout = self._page_frame("shortcuts", "Keyboard Shortcuts",
                                  "Single-key shortcuts of the Viewer. Search, restore, export or import them here.")
        from app.settings.shortcuts_page import ShortcutsPage

        tools = QHBoxLayout()
        self.shortcut_search = QLineEdit()
        self.shortcut_search.setObjectName("shortcutSearch")
        self.shortcut_search.setPlaceholderText("Search commands or keys")
        self.shortcut_search.setClearButtonEnabled(True)
        tools.addWidget(self.shortcut_search, 1)
        self.shortcut_restore_all = QPushButton("Restore all defaults")
        self.shortcut_export = QPushButton("Export…")
        self.shortcut_import = QPushButton("Import…")
        for button in (self.shortcut_restore_all, self.shortcut_export, self.shortcut_import):
            tools.addWidget(button)
        layout.addLayout(tools)
        self.shortcuts_page = ShortcutsPage(self.localizer, self)          # v2.1.6
        layout.addWidget(self.shortcuts_page)
        layout.addStretch(1)
        self.shortcut_search.textChanged.connect(self._filter_shortcuts)
        self.shortcut_restore_all.clicked.connect(self._restore_all_shortcuts)
        self.shortcut_export.clicked.connect(self._export_shortcuts)
        self.shortcut_import.clicked.connect(self._import_shortcuts)
        # Plots & Analysis › 3D & Plots
        layout = self._page_frame("three_d", "3D & Plots",
                                  "The 3D Surface window: display performance and the style of exported figures.")
        layout.addWidget(self._build_three_d_page())
        layout.addStretch(1)
        # System & Advanced › Performance
        layout = self._page_frame("performance", "System performance",
                                  "How much of this computer LabLogViewer may use for calculations and drawing.")
        self._build_performance_page(layout)
        # About & Diagnostics
        layout = self._page_frame("about", "Diagnostics & About",
                                  "Version, licences, the environment for bug reports, and resetting settings.")
        self._build_about_page(layout)
        # Desktop Pet
        layout = self._page_frame("pet", "Desktop Pet", "A small companion next to LabLogViewer.")
        from app.gui.pet_page import PetPage

        self.pet_page = PetPage(self.localizer, self)
        layout.addWidget(self.pet_page, 1)

    # -- navigation ---------------------------------------------------------------------------------------
    def _tr(self, text: str) -> str:
        from app.localization.manager import translate_text

        return translate_text(text, self.localizer.language)

    def _fill_nav(self) -> None:
        from PySide6.QtGui import QFont

        from app.settings.nav import CATEGORIES, INDENT_ROLE, PAGE_INDENT, nav_icon

        self._nav_rows: dict[str, int] = {}
        color = self.palette().color(self.foregroundRole())
        self.sections.blockSignals(True)
        self.sections.clear()
        for category, pages in CATEGORIES:
            header = QListWidgetItem(self._tr(category))
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            font = QFont(self.font())
            font.setPointSizeF(max(font.pointSizeF() - 1.5, 9.0))
            font.setBold(True)
            header.setFont(font)
            header.setForeground(self.palette().color(self.palette().ColorRole.PlaceholderText))
            header.setSizeHint(QSize(184, 26))
            header.setData(Qt.ItemDataRole.UserRole, None)
            self.sections.addItem(header)
            for page, title, icon_kind in pages:
                item = QListWidgetItem(nav_icon(icon_kind, color), self._tr(title))
                item.setSizeHint(QSize(184, 28))
                item.setData(Qt.ItemDataRole.UserRole, ("page", page, None))
                item.setData(INDENT_ROLE, PAGE_INDENT)
                self._nav_rows[page] = self.sections.count()
                self.sections.addItem(item)
        self.sections.blockSignals(False)
        current = getattr(self, "_current_page", None)
        if current in self._nav_rows:
            self.sections.setCurrentRow(self._nav_rows[current])

    def _nav_row_changed(self, row: int) -> None:
        item = self.sections.item(row)
        data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if self.search.text().strip() or not data:
            return
        self._show(data[1])

    def _show(self, page: str) -> None:
        self._current_page = page
        self.pages.setCurrentIndex(self.PAGES.index(page))
        self._page_changed(self.PAGES.index(page))

    def show_page(self, name: str) -> None:
        from app.settings.nav import ALIASES

        name = ALIASES.get(name, name)
        if self.search.text():
            self.search.clear()
        self._show(name)
        row = self._nav_rows.get(name)
        if row is not None and self.sections.currentRow() != row:
            self.sections.blockSignals(True)
            self.sections.setCurrentRow(row)
            self.sections.blockSignals(False)

    # -- search ------------------------------------------------------------------------------------------
    def _search_changed(self, text: str) -> None:
        if not text.strip():
            self._fill_nav()
            return
        from app.settings.nav import CATEGORIES, control_entries, matches, nav_icon

        query = text.strip()
        color = self.palette().color(self.foregroundRole())
        pages, controls = [], []
        for category, page_list in CATEGORIES:
            for page, title, icon_kind in page_list:
                path = f"{self._tr(category)} › {self._tr(title)}"
                content = self._page_widgets[page]
                heading = " ".join(w.text() for w in content.findChildren(QLabel)
                                   if w.objectName() in ("settingsPageTitle", "settingsPageDescription"))
                heading += " " + " ".join(g.title() for g in content.findChildren(QGroupBox))   # its sections
                if matches(f"{self._tr(title)} {title} {heading}", query):
                    pages.append((self._tr(title), path, ("page", page, None), icon_kind))
                for label, haystack, widget in control_entries(content):
                    if matches(haystack, query):
                        controls.append((label, path, ("control", page, widget), icon_kind))
        results = (pages + controls)[:40]
        self.sections.blockSignals(True)
        self.sections.clear()
        if not results:
            empty = QListWidgetItem(self._tr("No matching settings"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.sections.addItem(empty)
        for name, path, data, icon_kind in results:
            item = QListWidgetItem(nav_icon(icon_kind, color), f"{name}\n{path}")
            item.setToolTip(f"{name}\n{path}")
            item.setSizeHint(QSize(184, 40))
            item.setData(Qt.ItemDataRole.UserRole, data)
            self.sections.addItem(item)
        self.sections.blockSignals(False)

    def _search_enter(self) -> None:
        item = self.sections.currentItem() or (self.sections.item(0) if self.sections.count() else None)
        if item is not None:
            self._result_activated(item)

    def _result_activated(self, item) -> None:
        data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not data or not self.search.text().strip():
            return
        kind, page, widget = data
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._fill_nav()
        self.show_page(page)
        area = self._page_scrolls[page]
        if kind == "page" or widget is None:
            area.verticalScrollBar().setValue(0)
            return
        QTimer.singleShot(0, lambda: self._reveal(area, widget))

    def _reveal(self, area: QScrollArea, widget: QWidget) -> None:
        """Scroll a control to about 56 px below the top and ring it softly for 1.6 s."""
        try:
            top = widget.mapTo(area.widget(), widget.rect().topLeft()).y()
        except RuntimeError:
            return
        area.verticalScrollBar().setValue(max(0, top - 56))
        _SearchHighlight(widget)

    # -- appearance -----------------------------------------------------------------------------------------
    def _style_selected(self, index: int) -> None:
        if self.theme_manager is None:
            return
        value = self.style_combo.itemData(index)
        if value == "glass":
            shade = self.shade_combo.currentData() or "system"
            self.theme_manager.set_mode(str(shade))
        elif value:
            self.theme_manager.set_mode(str(value))

    def _shade_selected(self, index: int) -> None:
        if self.theme_manager is not None and self.style_combo.currentData() == "glass":
            self.theme_manager.set_mode(str(self.shade_combo.itemData(index)))

    def _sync_appearance(self, mode: str) -> None:
        glass = mode in ("light", "dark", "system")
        for combo, value in ((self.style_combo, "glass" if glass else mode),
                             (self.shade_combo, mode if glass else None)):
            if value is None:
                continue
            index = combo.findData(value)
            if index >= 0 and index != combo.currentIndex():
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)
        for widget in self._solara_only:
            self._show_row(widget, not glass)
        for widget in self._glass_only:
            self._show_row(widget, glass)
        if hasattr(self, "personal_note"):
            self.personal_note.setVisible(not glass)
            tabs = getattr(self.personal_page, "tabs", None)
            if tabs is not None and tabs.count() > 1:
                tabs.setTabVisible(0, glass)                   # colours: liquid glass only
                if not glass and tabs.currentIndex() == 0:
                    tabs.setCurrentIndex(1)

    def _open_licenses(self) -> None:
        from app.gui.license_dialog import LicenseDialog

        dialog = LicenseDialog(self.localizer, self)
        dialog.licenses_changed.connect(self.personal_page._licenses_changed)
        dialog.licenses_changed.connect(self.pet_page._licenses_changed)
        dialog.exec()

    @staticmethod
    def _scrolling(page: QWidget) -> QWidget:
        """Let a tall page scroll instead of forcing the whole dialog to grow."""
        from PySide6.QtWidgets import QFrame, QScrollArea

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(page)
        return area

    def _build_appearance_page(self, layout: QVBoxLayout) -> None:
        """Style (Solara or liquid glass) and what belongs to it, plots, language, icons."""
        from app.gui.glass import GlassSlider, optical_glass_available

        store = getattr(self.localizer, "store", None)
        self._solara_only: list[QWidget] = []
        self._glass_only: list[QWidget] = []
        style_group = QGroupBox("Appearance style")
        form = QFormLayout(style_group)
        self.style_combo = QComboBox()
        self.style_combo.setObjectName("settingsStyleSelector")
        for text, value in (("Moonlight (fixed)", "moonlight"), ("Solar Cycle (follows time)", "solar"),
                            ("Daylight (fixed)", "daylight"), ("Off (Liquid Glass)", "glass")):
            self.style_combo.addItem(text, value)
        self.appearance_combo = self.style_combo                 # older name
        self.theme_label = QLabel("Solara light")
        form.addRow(self.theme_label, self.style_combo)
        # Solara: light intensity and what the light does
        self.density_combo = QComboBox()
        self.density_combo.setObjectName("settingsLightIntensity")
        for text, value in (("Minimal", "minimal"), ("Natural", "natural"), ("Studio", "studio")):
            self.density_combo.addItem(text, value)
        density_label = QLabel("Light intensity")
        form.addRow(density_label, self.density_combo)
        light_note = self._note("Light and shade follow one light source; the light decides how light or "
                                "dark the windows are (Solar Cycle follows the time of day).")
        form.addRow(QLabel(""), light_note)
        self._solara_only += [density_label, self.density_combo, light_note]
        # Liquid glass: shade, glass quality and the material dials
        self.shade_combo = QComboBox()
        self.shade_combo.setObjectName("settingsGlassShade")
        for text, value in (("Follow System", "system"), ("Light", "light"), ("Dark", "dark")):
            self.shade_combo.addItem(text, value)
        shade_label = QLabel("Light or dark")
        form.addRow(shade_label, self.shade_combo)
        self.glass_quality_combo = QComboBox()
        self.glass_quality_combo.setObjectName("settingsGlassQuality")
        for text, value in (("Automatic", "auto"), ("High quality", "high"), ("Light (no refraction)", "light"),
                            ("Off (solid)", "off")):
            self.glass_quality_combo.addItem(text, value)
        quality_label = QLabel("Glass quality")
        form.addRow(quality_label, self.glass_quality_combo)
        self.glass_sliders = {}
        self.glass_labels = {}
        available = optical_glass_available() or True
        for key, text in (("thickness", "browser.glass_thickness"), ("frost", "browser.glass_frost")):
            slider = GlassSlider()
            slider.setObjectName(f"settingsGlass{key.title()}Slider")
            slider.setMinimumWidth(180)
            slider.setEnabled(available)
            slider.setToolTip(self.localizer.text(f"browser.glass_{key}_tip"))
            slider.valueChanged.connect(lambda _value: self._glass_changed(final=False))
            slider.released.connect(lambda _value: self._glass_changed(final=True))
            label = QLabel(self.localizer.text(text))
            form.addRow(label, slider)
            self.glass_sliders[key] = slider
            self.glass_labels[key] = label
            self._glass_only += [label, slider]
        self._glass_only += [shade_label, self.shade_combo, quality_label, self.glass_quality_combo]
        self._build_backdrop_rows(form, store)
        self.glass_group = style_group                            # older name
        # Both styles: scroll bars
        self.scrollbar_fade_check = QCheckBox("Fade scroll bars when not in use")
        self.scrollbar_fade_check.setObjectName("settingsScrollbarFade")
        form.addRow(QLabel("Scroll bars"), self.scrollbar_fade_check)
        form.addRow(QLabel(""), self._note("Off: scroll bars stay visible beside the content (lists get a little "
                                            "narrower)."))
        layout.addWidget(style_group)

        plots = QGroupBox("Plots")
        plot_form = QFormLayout(plots)
        self.advanced_group = plots                               # older name
        self.scientific_plot_combo = QComboBox()
        self.scientific_plot_combo.setObjectName("settingsScientificPlotSelector")
        self.export_plot_combo = QComboBox()
        self.export_plot_combo.setObjectName("settingsExportBackgroundSelector")
        for combo in (self.scientific_plot_combo, self.export_plot_combo):
            for text, value in (("Follow the theme colours", "theme"), ("Always white", "white")):
                combo.addItem(text, value)
        self.scientific_plot_label = QLabel(self.localizer.text("settings.scientific_plot_appearance"))
        self.export_plot_label = QLabel(self.localizer.text("settings.export_plot_background"))
        plot_form.addRow(self.scientific_plot_label, self.scientific_plot_combo)
        plot_form.addRow(self.export_plot_label, self.export_plot_combo)
        plot_form.addRow(QLabel(""), self._note("Following the theme, axes and text take the window colours; data "
                                                "lines that would not stand out are made lighter or darker. "
                                                "Colour maps and the data are never changed."))
        layout.addWidget(plots)

        language = QGroupBox("Language")
        language_layout = QVBoxLayout(language)
        self.english = QRadioButton(self.localizer.text("language.english"))
        self.traditional_chinese = QRadioButton(self.localizer.text("language.traditional_chinese"))
        self.language_group = QButtonGroup(self)
        self.language_group.setExclusive(True)
        self.language_group.addButton(self.english)
        self.language_group.addButton(self.traditional_chinese)
        language_layout.addWidget(self.english)
        language_layout.addWidget(self.traditional_chinese)
        layout.addWidget(language)
        layout.addWidget(self._build_app_icon_group())
        layout.addWidget(self._build_three_d_icon_group())
        layout.addStretch(1)

        if store is not None and hasattr(store, "solara_density"):
            self.density_combo.setCurrentIndex(self.density_combo.findData(store.solara_density()))
            self.glass_quality_combo.setCurrentIndex(self.glass_quality_combo.findData(store.glass_quality()))
            self.scrollbar_fade_check.setChecked(store.scrollbar_fade())
        self.density_combo.currentIndexChanged.connect(
            lambda i: self.theme_manager.set_solara_density(self.density_combo.itemData(i))
            if self.theme_manager is not None else None)
        self.glass_quality_combo.currentIndexChanged.connect(
            lambda i: self.theme_manager.set_glass_quality(self.glass_quality_combo.itemData(i))
            if self.theme_manager is not None else None)
        self.scrollbar_fade_check.toggled.connect(
            lambda on: self.theme_manager.set_scrollbar_fade(on) if self.theme_manager is not None else None)
        self.scientific_plot_combo.currentIndexChanged.connect(
            lambda index: self.theme_manager.set_scientific_plot_appearance(
                self.scientific_plot_combo.itemData(index)) if self.theme_manager is not None else None)
        self.export_plot_combo.currentIndexChanged.connect(
            lambda index: self.theme_manager.set_export_plot_background(
                self.export_plot_combo.itemData(index)) if self.theme_manager is not None else None)
        if self.theme_manager is not None:
            self.theme_manager.scientific_plot_appearance_changed.connect(self._sync_plot_appearance)
            self.theme_manager.export_plot_background_changed.connect(self._sync_plot_appearance)
            self.theme_manager.glass_material_changed.connect(self._sync_glass)
            self._sync_plot_appearance()
            self._sync_glass(*self.theme_manager.glass_material, True)
        else:
            for widget in (self.scientific_plot_combo, self.export_plot_combo, *self.glass_sliders.values()):
                widget.setEnabled(False)

    # -- v1.0.11: glass background picture ---------------------------------------------------------
    def _build_backdrop_rows(self, form: QFormLayout, store) -> None:
        from PySide6.QtWidgets import QSlider

        self._backdrop_store = store if store is not None and hasattr(store, "backdrop") else None
        row = QWidget()
        buttons = QHBoxLayout(row)
        buttons.setContentsMargins(0, 0, 0, 0)
        self.backdrop_choose_button = QPushButton("Choose Picture…")
        self.backdrop_choose_button.setObjectName("settingsBackdropChoose")
        self.backdrop_recrop_button = QPushButton("Crop Again…")
        self.backdrop_remove_button = QPushButton("Remove")
        for button in (self.backdrop_choose_button, self.backdrop_recrop_button, self.backdrop_remove_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.backdrop_choose_button.clicked.connect(self._choose_backdrop)
        self.backdrop_recrop_button.clicked.connect(lambda: self._crop_backdrop(None))
        self.backdrop_remove_button.clicked.connect(self._remove_backdrop)
        picture_label = QLabel("Background picture")
        form.addRow(picture_label, row)
        self.backdrop_status = self._note("")
        form.addRow(QLabel(""), self.backdrop_status)
        opacity_row = QWidget()
        opacity_layout = QHBoxLayout(opacity_row)
        opacity_layout.setContentsMargins(0, 0, 0, 0)
        self.backdrop_opacity = QSlider(Qt.Orientation.Horizontal)
        self.backdrop_opacity.setObjectName("settingsBackdropOpacity")
        self.backdrop_opacity.setRange(5, 100)
        self.backdrop_opacity.setToolTip("Recommended: 15 %")
        self.backdrop_opacity_value = QLabel()
        self.backdrop_opacity_value.setMinimumWidth(110)
        opacity_layout.addWidget(self.backdrop_opacity, 1)
        opacity_layout.addWidget(self.backdrop_opacity_value)
        opacity_label = QLabel("Picture opacity")
        form.addRow(opacity_label, opacity_row)
        self.backdrop_warning = QLabel("")
        self.backdrop_warning.setObjectName("settingsBackdropWarning")
        self.backdrop_warning.setWordWrap(True)
        self.backdrop_warning.setStyleSheet("color: #C25A00;")
        form.addRow(QLabel(""), self.backdrop_warning)
        self.backdrop_plots_check = QCheckBox("Show the picture over plots too")
        self.backdrop_plots_check.setObjectName("settingsBackdropPlots")
        self.backdrop_animate_check = QCheckBox("Play GIF animation")
        form.addRow(QLabel(""), self.backdrop_plots_check)
        form.addRow(QLabel(""), self.backdrop_animate_check)
        note = self._note("Kept only on this computer. Plots, maps and 3D views keep their own background "
                          "unless the option above is on. GIFs play at most 15 frames a second and pause "
                          "while their window is in the background.")
        form.addRow(QLabel(""), note)
        self._glass_only += [picture_label, row, self.backdrop_status, opacity_label, opacity_row,
                             self.backdrop_warning,
                             self.backdrop_plots_check, self.backdrop_animate_check, note]
        self._sync_backdrop()
        self.backdrop_opacity.valueChanged.connect(
            lambda value: (self._show_backdrop_opacity(value), self._set_backdrop(opacity=value / 100.0)))
        self.backdrop_plots_check.toggled.connect(lambda on: self._set_backdrop(plots=on))
        self.backdrop_animate_check.toggled.connect(lambda on: self._set_backdrop(animate=on))

    def _sync_backdrop(self) -> None:
        store = self._backdrop_store
        value = store.backdrop() if store is not None else {"file": "", "opacity": 0.15, "plots": False,
                                                            "animate": True}
        from pathlib import Path

        has = bool(value.get("file")) and Path(value["file"]).is_file()
        for widget, setter, state in ((self.backdrop_opacity, "setValue", round(value["opacity"] * 100)),
                                      (self.backdrop_plots_check, "setChecked", value["plots"]),
                                      (self.backdrop_animate_check, "setChecked", value["animate"])):
            widget.blockSignals(True)
            getattr(widget, setter)(state)
            widget.blockSignals(False)
        self._show_backdrop_opacity(round(value["opacity"] * 100))
        self.backdrop_status.setText(Path(value["file"]).name if has else "No picture")
        for widget in (self.backdrop_recrop_button, self.backdrop_remove_button, self.backdrop_opacity,
                       self.backdrop_plots_check, self.backdrop_animate_check):
            widget.setEnabled(has and store is not None)
        self.backdrop_choose_button.setEnabled(store is not None)

    def _show_backdrop_opacity(self, percent: int) -> None:
        """The value, "(recommended)" at 15 %, and a warning above 30 % (readability)."""
        from app.settings.store import BACKDROP_OPACITY, BACKDROP_OPACITY_WARN

        recommended = round(BACKDROP_OPACITY * 100)
        self.backdrop_opacity_value.setText(f"{percent} % (recommended)" if percent == recommended
                                            else f"{percent} %")
        warn = percent > round(BACKDROP_OPACITY_WARN * 100)
        self.backdrop_warning.setText(
            "Above 30 % the picture can make text and data harder to read; 15 % is recommended." if warn else "")

    def _set_backdrop(self, **changes) -> None:
        if self._backdrop_store is None:
            return
        value = self._backdrop_store.set_backdrop(**changes)
        from app.gui.backdrop import refresh_all

        refresh_all(value)
        self._sync_backdrop()

    @staticmethod
    def _screen_shapes() -> tuple[float, float | None]:
        """(landscape width : height, portrait width : height or None when no portrait screen)."""
        from PySide6.QtWidgets import QApplication

        landscape, portrait = None, None
        screens = [QApplication.primaryScreen(), *QApplication.screens()]
        for screen in screens:
            if screen is None:
                continue
            geometry = screen.geometry()
            if geometry.width() <= 0 or geometry.height() <= 0:
                continue
            aspect = geometry.width() / geometry.height()
            if aspect >= 1 and landscape is None:
                landscape = aspect
            elif aspect < 1 and portrait is None:
                portrait = aspect
        return landscape or 16 / 10, portrait

    def _choose_backdrop(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from app.gui.backdrop import PICTURE_FILTER, first_frame, import_picture

        path, _ = QFileDialog.getOpenFileName(self, "Choose Background Picture", "", PICTURE_FILTER)
        if not path:
            return
        if first_frame(path).isNull():
            QMessageBox.warning(self, "Background picture", "This file cannot be read as a picture.")
            return
        self._crop_backdrop(str(import_picture(path)))

    def _crop_backdrop(self, new_file: str | None) -> None:
        """Crop for the landscape screen, then (when a portrait screen is connected) once more for it."""
        from app.gui.backdrop import first_frame
        from app.gui.backdrop_crop import crop_and_rotate, crop_picture, rotated

        store = self._backdrop_store
        if store is None:
            return
        current = store.backdrop()
        file = new_file or current.get("file")
        if not file:
            return
        image = first_frame(file)
        if image.isNull():
            return
        landscape, portrait = self._screen_shapes()
        keep = new_file is None
        # 1.1.2: the first crop window can also turn the picture (↺ / ↻); the portrait crop uses that turn
        chosen = crop_and_rotate(image, landscape,
                                 f"Crop for the landscape screen (width : height = {landscape:.2f})",
                                 self, current.get("crop") if keep else None,
                                 rotation=int(current.get("rotation", 0) or 0) if keep else 0)
        if chosen is None:
            return
        crop, rotation = chosen
        if keep and rotation != int(current.get("rotation", 0) or 0):
            keep = False                                  # turned: the old portrait crop no longer fits
        image = rotated(image, rotation)
        portrait_crop = current.get("portrait_crop") if keep else None
        if portrait is not None:
            answer = QMessageBox.question(
                self, "Background picture",
                "A portrait screen is connected. Crop a second, portrait version for it?")
            if answer == QMessageBox.StandardButton.Yes:
                chosen = crop_picture(image, portrait,
                                      f"Crop for the portrait screen (width : height = {portrait:.2f})",
                                      self, portrait_crop)
                portrait_crop = chosen if chosen is not None else portrait_crop
            else:
                portrait_crop = None
        self._set_backdrop(file=file, crop=crop, portrait_crop=portrait_crop, rotation=rotation)

    def _remove_backdrop(self) -> None:
        self._set_backdrop(file="", crop=None, portrait_crop=None)

    def _build_performance_page(self, layout: QVBoxLayout) -> None:
        import os

        store = getattr(self.localizer, "store", None)
        cores = os.cpu_count() or 1
        cpu = QGroupBox("Processor")
        cpu_form = QFormLayout(cpu)
        self.cores_label = QLabel(f"{cores}")
        cpu_form.addRow(QLabel("Logical cores detected"), self.cores_label)
        self.cpu_threads_spin = QSpinBox()
        self.cpu_threads_spin.setObjectName("settingsCpuThreads")
        self.cpu_threads_label = QLabel(self.localizer.text("settings.cpu_threads"))
        self.cpu_threads_spin.setToolTip(self.localizer.text("settings.cpu_threads_tip"))
        if store is not None and hasattr(store, "cpu_threads"):
            self.cpu_threads_spin.setRange(1, store.available_cpu_threads())
            self.cpu_threads_spin.setValue(store.cpu_threads())
            self.cpu_threads_spin.valueChanged.connect(self._set_cpu_threads)
        else:
            self.cpu_threads_spin.setEnabled(False)
        cpu_form.addRow(self.cpu_threads_label, self.cpu_threads_spin)
        self.budget = _BudgetSquares(cores)
        self.budget.set_value(self.cpu_threads_spin.value())
        self.cpu_threads_spin.valueChanged.connect(self.budget.set_value)
        cpu_form.addRow(QLabel("Background work budget"), self.budget)
        cpu_form.addRow(QLabel(""), self._note("Lit squares: calculations that may run at the same time "
                                               "(fits, maps, 3D preparation). Takes effect at once."))
        self.performance_button = QPushButton(self.localizer.text("settings.performance_monitor"))
        self.performance_button.setObjectName("settingsPerformanceMonitor")
        self.performance_button.setToolTip(self.localizer.text("settings.performance_monitor_tip"))
        self.performance_button.clicked.connect(self._open_performance_monitor)
        cpu_form.addRow(QLabel(""), self.performance_button)
        layout.addWidget(cpu)
        gpu = QGroupBox("Graphics (GPU)")
        gpu_layout = QVBoxLayout(gpu)
        self.gpu_status = QLabel(_gpu_status())
        self.gpu_status.setWordWrap(True)
        gpu_layout.addWidget(self.gpu_status)
        gpu_layout.addWidget(self._note("Uses the GPU: the 3D Surface window. Everything else draws without it. "
                                        "The 3D display profile is under Plots & Analysis › 3D & Plots."))
        gpu_layout.addLayout(self._build_analysis_gpu_row(store))
        gpu_layout.addWidget(self._note("Applies only to the Fitting and 3D windows; the main window is not "
                                        "affected. Takes effect the next time Fitting or 3D opens."))
        self.analysis_gpu_last = QLabel(_analysis_gpu_last(self.localizer))
        self.analysis_gpu_last.setObjectName("settingsAnalysisGpuLast")
        self.analysis_gpu_last.setWordWrap(True)
        gpu_layout.addWidget(self.analysis_gpu_last)
        layout.addWidget(gpu)
        layout.addStretch(1)

    def _build_analysis_gpu_row(self, store) -> QHBoxLayout:
        """Settings > Performance > Graphics: how the Fitting / 3D process draws."""
        from app.core import analysis_gpu

        row = QHBoxLayout()
        self.analysis_gpu_label = QLabel("Fitting & 3D drawing method")
        self.analysis_gpu_combo = QComboBox()
        self.analysis_gpu_combo.setObjectName("settingsAnalysisGpu")
        for value in analysis_gpu.choices():
            self.analysis_gpu_combo.addItem(analysis_gpu.LABELS[value], value)
        row.addWidget(self.analysis_gpu_label)
        row.addWidget(self.analysis_gpu_combo)
        row.addStretch(1)
        if store is None or not hasattr(store, "analysis_gpu"):
            self.analysis_gpu_combo.setEnabled(False)
            return row
        current = analysis_gpu.effective(store.analysis_gpu())
        self.analysis_gpu_combo.setCurrentIndex(max(0, self.analysis_gpu_combo.findData(current)))
        self.analysis_gpu_combo.currentIndexChanged.connect(self._analysis_gpu_chosen)
        return row

    def _analysis_gpu_chosen(self, index: int) -> None:
        store = getattr(self.localizer, "store", None)
        value = self.analysis_gpu_combo.itemData(index)
        if store is None or value is None or store.analysis_gpu() == value:
            return
        store.set_analysis_gpu(value)

    def _start_tutorial(self) -> None:
        from app.tutorial.tour import start_from_anywhere

        start_from_anywhere(closing=self.window())

    def _build_about_page(self, layout: QVBoxLayout) -> None:
        from app.gui.app_icon import current_app_icon

        brand = QHBoxLayout()
        brand.setSpacing(18)
        logo = QLabel()
        logo.setObjectName("aboutLogo")
        try:
            logo.setPixmap(current_app_icon().pixmap(128, 128))
        except Exception:
            pass
        logo.setFixedSize(128, 128)
        logo_column = QVBoxLayout()
        logo_column.setSpacing(6)
        logo_column.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        brand.addLayout(logo_column)
        words = QVBoxLayout()
        name = QLabel("LabLogViewer")
        name.setObjectName("aboutName")
        font = name.font()
        font.setPointSizeF(34)
        font.setBold(True)
        name.setFont(font)
        words.addWidget(name)
        self.about_version = QLabel(f"v{__version__}")
        words.addWidget(self.about_version)
        words.addStretch(1)
        self.about_content = QLabel()
        self.about_content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.about_content.setWordWrap(True)
        words.addWidget(self.about_content)

        # v1.1.0 (user, 2026-12-09): What's New, updates, licences and the tutorial as plain buttons under the
        # logo (no framed box); the tutorial last
        self.help_box = QWidget()
        self.help_box.setObjectName("aboutHelpButtons")
        help_layout = QVBoxLayout(self.help_box)
        help_layout.setContentsMargins(0, 0, 0, 0)
        help_layout.setSpacing(6)
        buttons_box = QWidget()                     # under the logo: one button per line
        licenses_row = QVBoxLayout(buttons_box)
        licenses_row.setSpacing(6)
        licenses_row.setContentsMargins(0, 0, 0, 0)
        self.whats_new_button = QPushButton(self.localizer.text("whatsnew.open"))
        self.whats_new_button.setObjectName("aboutWhatsNew")
        self.whats_new_button.clicked.connect(self._open_whats_new)
        licenses_row.addWidget(self.whats_new_button)
        self.check_update_button = QPushButton(self.localizer.text("update.check"))
        self.check_update_button.setObjectName("aboutCheckUpdate")
        self.check_update_button.clicked.connect(self._check_for_updates)
        licenses_row.addWidget(self.check_update_button)
        self.license_button = QPushButton(self.localizer.text("license.open"))      # v1.1.0: beside the update
        self.license_button.setObjectName("aboutLicenses")
        self.license_button.setToolTip("Third-party licences")
        self.license_button.clicked.connect(self._open_licenses)
        licenses_row.addWidget(self.license_button)
        help_layout.addWidget(buttons_box)
        self.tutorial_button = QPushButton("Beginner Tutorial")
        self.tutorial_button.setObjectName("aboutTutorial")
        self.tutorial_button.setToolTip("Follow the light through one real round on simulated data.")
        self.tutorial_button.clicked.connect(self._start_tutorial)
        help_layout.addWidget(self.tutorial_button)
        # the buttons end level with the last line of the text (© …): both columns bottom-aligned
        logo_column.addStretch(1)
        logo_column.addWidget(self.help_box)
        brand.addLayout(words, 1)
        layout.addLayout(brand)
        diagnostics = QGroupBox("Diagnostics and maintenance")
        diag_layout = QVBoxLayout(diagnostics)
        self.debug_page = DebugPage(self.localizer, self)
        self.debug_page.setMinimumHeight(260)
        diag_layout.addWidget(self.debug_page)
        tools = QHBoxLayout()
        self.open_logs_button = QPushButton("Open log folder")
        self.copy_location_button = QPushButton("Copy location")
        self.settings_path_button = QPushButton("Show settings file path")
        for button in (self.open_logs_button, self.copy_location_button, self.settings_path_button):
            tools.addWidget(button)
        tools.addStretch(1)
        diag_layout.addLayout(tools)
        self.maintenance_status = QLabel("")
        self.maintenance_status.setWordWrap(True)
        self.maintenance_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        diag_layout.addWidget(self.maintenance_status)
        layout.addWidget(diagnostics)
        reset = QGroupBox("Reset")
        reset_layout = QVBoxLayout(reset)
        reset_layout.addWidget(self._note("Restores every setting to its default after keeping a backup. Your "
                                          "records (stars, tags, marks, sessions) are kept."))
        self.reset_all_button = QPushButton("Reset all settings…")
        self.reset_all_button.setObjectName("settingsResetAll")
        reset_layout.addWidget(self.reset_all_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(reset)
        layout.addStretch(1)
        self.open_logs_button.clicked.connect(self._open_logs)
        self.copy_location_button.clicked.connect(self._copy_logs_location)
        self.settings_path_button.clicked.connect(self._show_settings_path)
        self.reset_all_button.clicked.connect(self._reset_all_settings)

    def _open_whats_new(self) -> None:
        from app import __version__
        from app.gui.whats_new import WhatsNewDialog

        self.whats_new_dialog = WhatsNewDialog(self.localizer, __version__, parent=self)
        self.whats_new_dialog.show()

    def _check_for_updates(self) -> None:
        """v2.1.2: ask the lab hub now; shows the update (with "Update now") or says it is up to date."""
        from app import __version__
        from app.gui.hub_updates import check_now

        check_now(self, self.localizer, __version__)

    def _build_net_cache_row(self):
        """v2.1.6: local copies of NAS data (VPN): how much space they take, and Clear."""
        row = QHBoxLayout()
        self.net_cache_label = QLabel()
        self.net_cache_label.setObjectName("netCacheLabel")
        self.net_cache_clear = QPushButton(self.localizer.text("settings.net_cache_clear"))
        self.net_cache_clear.setObjectName("netCacheClear")
        self.net_cache_clear.clicked.connect(self._clear_net_cache)
        from PySide6.QtWidgets import QDoubleSpinBox

        from app.core import net_cache

        self.net_cache_limit_label = QLabel(self.localizer.text("settings.net_cache_limit"))
        self.net_cache_limit = QDoubleSpinBox()                 # v1.1.0: default 5 GB, no upper bound
        self.net_cache_limit.setObjectName("netCacheLimit")
        self.net_cache_limit.setDecimals(0)
        self.net_cache_limit.setRange(1, 1_000_000)
        self.net_cache_limit.setSuffix(" GB")
        self.net_cache_limit.setValue(round(net_cache.limit_gb()))
        self.net_cache_limit.setToolTip(self.localizer.text("settings.net_cache_limit_tip"))
        self.net_cache_limit.setEnabled(not os.environ.get("LABLOGVIEWER_NET_CACHE_GB"))
        self.net_cache_limit.editingFinished.connect(self._net_cache_limit_chosen)
        row.addWidget(self.net_cache_label, 1)
        row.addWidget(self.net_cache_limit_label)
        row.addWidget(self.net_cache_limit)
        row.addWidget(self.net_cache_clear)
        self._show_net_cache()
        return row

    def _net_cache_limit_chosen(self) -> None:
        from app.core import net_cache

        if abs(self.net_cache_limit.value() - net_cache.limit_gb()) >= 0.5:
            net_cache.set_limit_gb(self.net_cache_limit.value())
            self._show_net_cache()

    def _show_net_cache(self) -> None:
        from app.core import net_cache

        files, size = net_cache.usage()
        self.net_cache_label.setText(self.localizer.text("settings.net_cache").format(
            n=files, mb=f"{size / (1 << 20):.0f}"))
        self.net_cache_label.setToolTip(self.localizer.text("settings.net_cache_tip"))

    def _clear_net_cache(self) -> None:
        from app.core import net_cache

        net_cache.clear()
        self._show_net_cache()

    def _build_auto_refresh_row(self):
        """How often the Browser checks the opened database for new / changed files."""
        from PySide6.QtWidgets import QHBoxLayout

        row = QHBoxLayout()
        self.auto_refresh_label = QLabel(self.localizer.text("settings.auto_refresh"))
        self.auto_refresh_combo = QComboBox()
        self.auto_refresh_combo.setObjectName("settingsAutoRefresh")
        self.auto_refresh_combo.setToolTip(self.localizer.text("settings.auto_refresh_tip"))
        self._fill_auto_refresh_combo()
        store = getattr(self.localizer, "store", None)
        if store is not None and hasattr(store, "auto_refresh_seconds"):
            self.auto_refresh_combo.setCurrentIndex(self.auto_refresh_combo.findData(store.auto_refresh_seconds()))
            self.auto_refresh_combo.currentIndexChanged.connect(self._auto_refresh_chosen)
        else:
            self.auto_refresh_combo.setEnabled(False)
        row.addWidget(self.auto_refresh_label)
        row.addWidget(self.auto_refresh_combo)
        row.addStretch(1)
        return row

    def _fill_auto_refresh_combo(self) -> None:
        current = self.auto_refresh_combo.currentData()
        blocked = self.auto_refresh_combo.blockSignals(True)
        self.auto_refresh_combo.clear()
        for seconds in (0, 1, 2, 5):
            label = (self.localizer.text("settings.auto_refresh_off") if seconds == 0
                     else self.localizer.text("settings.auto_refresh_n").format(n=seconds))
            self.auto_refresh_combo.addItem(label, seconds)
        if current is not None:
            self.auto_refresh_combo.setCurrentIndex(self.auto_refresh_combo.findData(current))
        self.auto_refresh_combo.blockSignals(blocked)

    def _auto_refresh_chosen(self, index: int) -> None:
        from app.gui.browser_window import BrowserWindow

        self.localizer.store.set_auto_refresh_seconds(self.auto_refresh_combo.itemData(index))
        for window in QApplication.topLevelWidgets():
            if isinstance(window, BrowserWindow):
                window.auto_refresher.apply_setting()

    def _build_app_icon_group(self) -> QGroupBox:
        """Seven application icons plus the user's own picture (no licence needed)."""
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QToolButton, QVBoxLayout

        from app.gui import app_icon

        self.app_icon_group = QGroupBox(self.localizer.text("settings.app_icon"))
        self.app_icon_group.setObjectName("settingsAppIcon")
        self.app_icon_group.setMinimumHeight(2 * (ICON_PX + 12) + 90)
        column = QVBoxLayout(self.app_icon_group)
        row = QGridLayout()
        column.addLayout(row)
        self.app_icon_buttons = QButtonGroup(self)
        self.app_icon_buttons.setExclusive(True)
        store = getattr(self.localizer, "store", None)
        current = store.app_icon() if store is not None and hasattr(store, "app_icon") else app_icon.DEFAULT
        for position, number in enumerate((*range(1, app_icon.COUNT + 1), app_icon.CUSTOM)):
            button = QToolButton()
            button.setObjectName(f"settingsAppIcon{number}" if number else "settingsAppIconCustom")
            button.setCheckable(True)
            button.setIconSize(QSize(ICON_PX, ICON_PX))
            button.setFixedSize(ICON_PX + 12, ICON_PX + 12)
            button.setAutoRaise(True)
            if number == app_icon.CUSTOM:
                button.setToolTip(self.localizer.text("settings.app_icon_custom"))
            else:
                button.setToolTip(self.localizer.text("settings.app_icon_n").format(n=number))
            button.setChecked(number == current)
            self.app_icon_buttons.addButton(button, number)
            row.addWidget(button, position // 4, position % 4)
        row.setColumnStretch(4, 1)
        self._refresh_custom_icon_button()
        actions = QHBoxLayout()
        column.addLayout(actions)
        self.app_icon_import_button = QPushButton(self.localizer.text("settings.app_icon_import"))
        self.app_icon_import_button.setObjectName("settingsAppIconImport")
        self.app_icon_import_button.clicked.connect(self._import_app_icon)
        actions.addWidget(self.app_icon_import_button)
        from app.gui import windows_shortcuts

        if windows_shortcuts.is_supported():
            self.shortcut_icon_button = QPushButton(self.localizer.text("settings.app_icon_shortcut"))
            self.shortcut_icon_button.setObjectName("settingsAppIconShortcut")
            self.shortcut_icon_button.setToolTip(self.localizer.text("settings.app_icon_shortcut_tip"))
            self.shortcut_icon_button.clicked.connect(self._create_desktop_shortcut)
            actions.addWidget(self.shortcut_icon_button)
        actions.addStretch(1)
        if store is None or not hasattr(store, "set_app_icon"):
            self.app_icon_group.setEnabled(False)
        else:
            self.app_icon_buttons.idClicked.connect(self._app_icon_chosen)
        return self.app_icon_group

    def _refresh_custom_icon_button(self) -> None:
        from app.gui import app_icon

        store = getattr(self.localizer, "store", None)
        button = self.app_icon_buttons.button(app_icon.CUSTOM)
        for number in range(1, app_icon.COUNT + 1):
            self.app_icon_buttons.button(number).setIcon(app_icon.app_icon(number))
        if app_icon.has_custom_icon(store):
            button.setIcon(app_icon.app_icon(app_icon.CUSTOM, store))
            button.setText("")
        else:
            button.setIcon(QIcon())
            button.setText("+")

    def _build_three_d_icon_group(self) -> QGroupBox:
        """The Fitting and 3D Surface windows' own icons (or your picture), or follow the app icon."""
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QToolButton, QVBoxLayout

        from app.gui import app_icon

        self.three_d_icon_group = QGroupBox(self.localizer.text("settings.three_d_icon"))
        self.three_d_icon_group.setObjectName("settingsThreeDIcon")
        self.three_d_icon_group.setMinimumHeight(2 * (ICON_PX + 12) + 36 + 90)
        column = QVBoxLayout(self.three_d_icon_group)
        row = QGridLayout()
        column.addLayout(row)
        self.three_d_icon_buttons = QButtonGroup(self)
        self.three_d_icon_buttons.setExclusive(True)
        store = getattr(self.localizer, "store", None)
        usable = store is not None and hasattr(store, "set_three_d_icon")
        current = store.three_d_icon() if usable else app_icon.THREE_D_DEFAULT
        for position, number in enumerate((*range(1, app_icon.THREE_D_COUNT + 1), app_icon.CUSTOM)):
            button = QToolButton()
            button.setObjectName(f"settingsThreeDIcon{number}" if number else "settingsThreeDIconCustom")
            button.setCheckable(True)
            button.setIconSize(QSize(ICON_PX, ICON_PX))
            button.setFixedSize(ICON_PX + 12, ICON_PX + 12)
            button.setAutoRaise(True)
            if number == app_icon.CUSTOM:
                button.setToolTip(self.localizer.text("settings.app_icon_custom"))
            else:
                button.setIcon(app_icon.three_d_icon(number))
                button.setToolTip(self.localizer.text("settings.three_d_icon_n").format(n=number))
            button.setChecked(number == current)
            self.three_d_icon_buttons.addButton(button, number)
            row.addWidget(button, position // 4, position % 4)
        self.three_d_icon_sync = QCheckBox(self.localizer.text("settings.three_d_icon_sync"))
        self.three_d_icon_sync.setObjectName("settingsThreeDIconSync")
        sync = bool(usable and store.three_d_icon_sync())
        self.three_d_icon_sync.setChecked(sync)
        for button in self.three_d_icon_buttons.buttons():
            button.setEnabled(not sync)
        row.setColumnStretch(4, 1)
        column.addWidget(self.three_d_icon_sync)              # its own line: the pictures fit narrow windows
        actions = QHBoxLayout()
        column.addLayout(actions)
        self.three_d_icon_import_button = QPushButton(self.localizer.text("settings.app_icon_import"))
        self.three_d_icon_import_button.setObjectName("settingsThreeDIconImport")
        self.three_d_icon_import_button.clicked.connect(self._import_three_d_icon)
        actions.addWidget(self.three_d_icon_import_button)
        actions.addStretch(1)
        self._refresh_three_d_custom_button()
        if not usable:
            self.three_d_icon_group.setEnabled(False)
        else:
            self.three_d_icon_buttons.idClicked.connect(self._three_d_icon_chosen)
            self.three_d_icon_sync.toggled.connect(self._three_d_icon_sync_toggled)
        return self.three_d_icon_group

    def _refresh_three_d_custom_button(self) -> None:
        from app.gui import app_icon

        store = getattr(self.localizer, "store", None)
        button = self.three_d_icon_buttons.button(app_icon.CUSTOM)
        if app_icon.has_custom_icon(store, True):
            button.setIcon(app_icon.three_d_icon(app_icon.CUSTOM, store))
            button.setText("")
        else:
            button.setIcon(QIcon())
            button.setText("+")

    def _import_three_d_icon(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self, self.localizer.text("settings.app_icon_import_title"), "",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp *.ico)")
        if path:
            cropped = self._crop_logo(path)                # 1.1.2: crop (square) and turn before importing
            if cropped is not None:
                self._import_three_d_icon_from(cropped)

    def _import_three_d_icon_from(self, path: str) -> bool:
        from PySide6.QtWidgets import QMessageBox

        from app.gui import app_icon

        store = self.localizer.store
        try:
            app_icon.import_custom_icon(path, store, three_d=True)
        except (ValueError, OSError):
            QMessageBox.warning(self, self.localizer.text("settings.three_d_icon"),
                                self.localizer.text("settings.app_icon_import_bad"))
            return False
        self._refresh_three_d_custom_button()
        self.three_d_icon_buttons.button(app_icon.CUSTOM).setChecked(True)
        self._three_d_icon_chosen(app_icon.CUSTOM, force=True)
        return True

    def _three_d_icon_chosen(self, number: int, force: bool = False) -> None:
        from app.gui import app_icon
        from app.gui.app_icon import apply_app_icon

        store = self.localizer.store
        if number == app_icon.CUSTOM and not force and not app_icon.has_custom_icon(store, True):
            self.three_d_icon_buttons.button(store.three_d_icon()).setChecked(True)
            self._import_three_d_icon()
            return
        store.set_three_d_icon(number)
        apply_app_icon(store)

    def _three_d_icon_sync_toggled(self, sync: bool) -> None:
        from app.gui.app_icon import apply_app_icon

        store = self.localizer.store
        store.set_three_d_icon_sync(sync)
        for button in self.three_d_icon_buttons.buttons():
            button.setEnabled(not sync)
        apply_app_icon(store)

    def _crop_logo(self, path: str) -> str | None:
        """1.1.2 (user, 2026-12-13): an imported logo is cropped to a square and can be turned 90° at a time.
        Returns the cropped picture (a temporary PNG) or None when cancelled; unreadable files pass through so
        the import reports them as before."""
        import tempfile

        from PySide6.QtGui import QImage

        from app.gui.backdrop_crop import crop_and_rotate, cropped_image

        image = QImage(path)
        if image.isNull():
            return path
        chosen = crop_and_rotate(image, 1.0, "Crop the logo (square). ↺ / ↻ turn it by 90°.", self,
                                 title="Crop Logo")
        if chosen is None:
            return None
        fraction, rotation = chosen
        result = cropped_image(image, fraction, rotation)
        target = Path(tempfile.mkdtemp(prefix="llv-logo-")) / "logo.png"
        return str(target) if result.save(str(target), "PNG") else path

    def _import_app_icon(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self, self.localizer.text("settings.app_icon_import_title"), "",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp *.ico)")
        if path:
            cropped = self._crop_logo(path)                # 1.1.2: crop (square) and turn before importing
            if cropped is not None:
                self._import_app_icon_from(cropped)

    def _import_app_icon_from(self, path: str) -> bool:
        from PySide6.QtWidgets import QMessageBox

        from app.gui import app_icon

        store = self.localizer.store
        try:
            app_icon.import_custom_icon(path, store)
        except (ValueError, OSError):
            QMessageBox.warning(self, self.localizer.text("settings.app_icon"),
                                self.localizer.text("settings.app_icon_import_bad"))
            return False
        self._refresh_custom_icon_button()
        self.app_icon_buttons.button(app_icon.CUSTOM).setChecked(True)
        self._app_icon_chosen(app_icon.CUSTOM, force=True)
        return True

    def _open_performance_monitor(self) -> None:
        from app.gui.performance_window import PerformanceWindow

        window = getattr(self, "_performance_window", None)
        from shiboken6 import isValid

        if window is None or not isValid(window):
            window = self._performance_window = PerformanceWindow()
        window.show()
        window.raise_()
        window.activateWindow()

    def _app_icon_chosen(self, number: int, force: bool = False) -> None:
        from app.gui import app_icon
        from app.gui.app_icon import apply_app_icon

        store = self.localizer.store
        if number == app_icon.CUSTOM and not force and not app_icon.has_custom_icon(store):
            self.app_icon_buttons.button(store.app_icon()).setChecked(True)
            self._import_app_icon()
            return
        store.set_app_icon(number)
        apply_app_icon(store)
        from app.gui import windows_shortcuts

        if windows_shortcuts.can_sync():                 # installed or from source: shortcuts and taskbar pins
            import threading

            threading.Thread(target=windows_shortcuts.update_shortcut_icons, args=(number,),
                             name="shortcut-icons", daemon=True).start()

    def _create_desktop_shortcut(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        from app.gui import windows_shortcuts

        try:
            path = windows_shortcuts.create_desktop_shortcut(self.localizer.store.app_icon())
        except (OSError, Exception) as error:
            QMessageBox.warning(self, self.localizer.text("settings.app_icon"), str(error))
            return
        QMessageBox.information(self, self.localizer.text("settings.app_icon"),
                                self.localizer.text("settings.app_icon_shortcut_done").format(path=path))

    def _build_three_d_page(self) -> QWidget:
        """3D Surface window settings: display performance and export style."""
        page = QWidget()
        layout = QVBoxLayout(page)
        self.three_d_title = QLabel(self.localizer.text("settings.three_d"))
        layout.addWidget(self.three_d_title)
        form = QFormLayout()
        self.three_d_profile_combo = QComboBox()
        self.three_d_profile_combo.setObjectName("settingsThreeDProfile")
        for profile in ("balanced", "quality", "economy"):
            self.three_d_profile_combo.addItem(self.localizer.text(f"settings.profile_{profile}"), profile)
        self.three_d_profile_combo.setToolTip(self.localizer.text("settings.three_d_profile_tip"))
        self.three_d_profile_label = QLabel(self.localizer.text("settings.three_d_profile"))
        form.addRow(self.three_d_profile_label, self.three_d_profile_combo)
        self.three_d_export_combo = QComboBox()
        self.three_d_export_combo.setObjectName("settingsThreeDExportStyle")
        for style in ("publication", "screen"):
            self.three_d_export_combo.addItem(self.localizer.text(f"settings.export_style_{style}"), style)
        self.three_d_export_combo.setToolTip(self.localizer.text("settings.three_d_export_style_tip"))
        self.three_d_export_label = QLabel(self.localizer.text("settings.three_d_export_style"))
        form.addRow(self.three_d_export_label, self.three_d_export_combo)
        layout.addLayout(form)
        layout.addStretch(1)
        store = getattr(self.localizer, "store", None)
        for combo, getter, setter in (
            (self.three_d_profile_combo, "three_d_profile", "set_three_d_profile"),
            (self.three_d_export_combo, "three_d_export_style", "set_three_d_export_style"),
        ):
            if store is not None and hasattr(store, getter):
                combo.setCurrentIndex(combo.findData(getattr(store, getter)()))
                combo.currentIndexChanged.connect(
                    lambda index, combo=combo, setter=getattr(store, setter): setter(combo.itemData(index)))
            else:
                combo.setEnabled(False)
        return page

    def _build_tag_root_group(self) -> QGroupBox:
        """The largest data folder that Retrieve by Tags can search (besides the open database)."""
        text = self.localizer.text
        group = QGroupBox(text("settings.tag_root"))
        group.setObjectName("settingsTagRoot")
        box = QVBoxLayout(group)
        note = QLabel(text("settings.tag_root_note"))
        note.setWordWrap(True)
        box.addWidget(note)
        row = QHBoxLayout()
        self.tag_root_path = QLabel()
        self.tag_root_path.setObjectName("settingsTagRootPath")
        self.tag_root_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.tag_root_path.setWordWrap(True)
        row.addWidget(self.tag_root_path, 1)
        browse = QPushButton(text("settings.tag_root_browse"))
        browse.clicked.connect(self._choose_tag_root)
        clear = QPushButton(text("settings.tag_root_clear"))
        clear.clicked.connect(lambda: self.set_tag_root(""))
        row.addWidget(browse)
        row.addWidget(clear)
        box.addLayout(row)
        self._show_tag_root()
        return group

    def _show_tag_root(self) -> None:
        root = self.localizer.store.tag_search_root()
        self.tag_root_path.setText(root or self.localizer.text("settings.tag_root_none"))

    def _choose_tag_root(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.localizer.text("settings.tag_root"),
                                                  self.localizer.store.tag_search_root())
        if folder:
            self.set_tag_root(folder)

    def set_tag_root(self, folder: str) -> None:
        self.localizer.store.set_tag_search_root(folder)
        self._show_tag_root()

    def _build_data_folder_group(self) -> QGroupBox:
        """Where everything kept outside HDF5 lives; movable with a folder browser."""
        self.data_folder_group = QGroupBox(self.localizer.text("settings.data_folder"))
        self.data_folder_group.setObjectName("settingsDataFolder")
        box = QVBoxLayout(self.data_folder_group)
        self.data_folder_path = QLabel()
        self.data_folder_path.setObjectName("settingsDataFolderPath")
        self.data_folder_path.setWordWrap(True)
        self.data_folder_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.data_folder_note = QLabel()
        self.data_folder_note.setWordWrap(True)
        box.addWidget(self.data_folder_path)
        box.addWidget(self.data_folder_note)
        row = QHBoxLayout()
        self.data_folder_browse = QPushButton(self.localizer.text("settings.data_folder_browse"))
        self.data_folder_open = QPushButton(self.localizer.text("settings.data_folder_open"))
        self.data_folder_default = QPushButton(self.localizer.text("settings.data_folder_default"))
        self.data_folder_browse.clicked.connect(self._browse_data_folder)
        self.data_folder_open.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_location.data_root()))))
        self.data_folder_default.clicked.connect(
            lambda: self._move_data_folder(data_location.default_data_root()))
        for button in (self.data_folder_browse, self.data_folder_open, self.data_folder_default):
            row.addWidget(button)
        row.addStretch(1)
        box.addLayout(row)
        self._sync_data_folder()
        return self.data_folder_group

    def _accept_cloud_risk(self, service: str) -> bool:
        """Cloud folders are not allowed unless the user accepts the risk explicitly."""
        from PySide6.QtWidgets import QCheckBox

        text = self.localizer.text
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(text("settings.data_folder"))
        box.setText(text("settings.cloud_blocked").format(service=service))
        consent = QCheckBox(text("settings.cloud_consent"))
        box.setCheckBox(consent)
        move = box.addButton(text("settings.cloud_move_anyway"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        move.setEnabled(False)
        consent.toggled.connect(move.setEnabled)
        box.exec()
        return box.clickedButton() is move and consent.isChecked()

    def _sync_data_folder(self) -> None:
        text = self.localizer.text
        current = data_location.data_root()
        self.data_folder_path.setText(f"{text('settings.data_folder_current')}: {current}")
        pending = data_location.pending_move()
        notice = data_location.startup_notice()
        service = data_location.cloud_service(current)
        if pending is not None:
            self.data_folder_note.setText(f"{text('settings.data_folder_pending')}: {pending}")
        elif service is not None:
            self.data_folder_note.setText(text("settings.cloud_current").format(service=service))
        elif notice:
            self.data_folder_note.setText(notice)
        else:
            self.data_folder_note.setText(text("settings.data_folder_tip"))
        self.data_folder_default.setEnabled(
            (pending or current).resolve() != data_location.default_data_root().resolve())

    def _browse_data_folder(self) -> None:
        start = str(data_location.data_root().parent)
        chosen = QFileDialog.getExistingDirectory(self, self.localizer.text("settings.data_folder_choose"), start)
        if chosen:
            self._move_data_folder(data_location.normalize_choice(chosen))

    def _move_data_folder(self, target) -> None:
        text = self.localizer.text
        try:
            try:
                result = data_location.request_move(target)
            except data_location.CloudLocationError as cloud:
                if not self._accept_cloud_risk(cloud.service):
                    return
                result = data_location.request_move(target, allow_cloud=True)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, text("settings.data_folder"), str(error))
            return
        if result == "occupied":
            answer = QMessageBox.question(
                self, text("settings.data_folder"), text("settings.data_folder_occupied").format(path=target))
            if answer != QMessageBox.StandardButton.Yes:
                return
            data_location.use_existing(target)
        self._sync_data_folder()
        if result == "same":
            return
        answer = QMessageBox.question(self, text("settings.data_folder"), text("settings.data_folder_restart"))
        if answer == QMessageBox.StandardButton.Yes:
            QApplication.closeAllWindows()
            QApplication.quit()

    def _page_changed(self, index: int) -> None:
        if self.PAGES[index] == "pet":
            self.pet_page.refresh()
        if self.PAGES[index] == "about":
            self.debug_page.refresh()

    # -- shortcuts tools ------------------------------------------------------------------------------
    def _filter_shortcuts(self, text: str) -> None:
        self.shortcuts_page.filter(text)

    def _restore_all_shortcuts(self) -> None:
        answer = QMessageBox.question(self, "Restore all shortcuts", "Restore every shortcut to its default key?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                      QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            self.shortcuts_page._reset()

    def _export_shortcuts(self) -> None:
        import json

        from app.core import shortcuts

        path, _ = QFileDialog.getSaveFileName(self, "Export shortcuts", "lablogviewer-shortcuts.json",
                                              "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(shortcuts.bindings(), stream, ensure_ascii=False, indent=2)

    def _import_shortcuts(self) -> None:
        import json

        from app.core import shortcuts

        path, _ = QFileDialog.getOpenFileName(self, "Import shortcuts", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as stream:
                table = json.load(stream)
            for action, key in table.items():
                if action in shortcuts.DEFAULTS:
                    shortcuts.set_key(action, str(key or ""))
        except (OSError, ValueError, AttributeError) as error:
            QMessageBox.warning(self, "Import shortcuts", f"Could not read {path}:\n{error}")
        self.shortcuts_page.load()

    # -- diagnostics and maintenance -----------------------------------------------------------------------
    def _logs_folder(self):
        from app.core.data_location import data_root

        folder = data_root() / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _open_logs(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._logs_folder())))

    def _copy_logs_location(self) -> None:
        QApplication.clipboard().setText(str(self._logs_folder()))
        self.maintenance_status.setText(f"Copied: {self._logs_folder()}")

    def _show_settings_path(self) -> None:
        store = getattr(self.localizer, "store", None)
        path = getattr(store, "path", None)
        self.maintenance_status.setText(f"Settings file: {path}" if path else "")

    def _reset_all_settings(self) -> None:
        """Back up the settings file, then restore the defaults (records are kept)."""
        import shutil
        from datetime import datetime

        box = QMessageBox(QMessageBox.Icon.Warning, "Reset all settings",
                          "Restore every setting to its default? A backup of the current settings is kept.",
                          parent=self)
        reset = box.addButton("Reset", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is not reset:
            return
        store = getattr(self.localizer, "store", None)
        path = getattr(store, "path", None)
        backup = None
        if path is not None and path.exists():
            backup = path.with_name(f"{path.stem}.backup-{datetime.now():%Y%m%d-%H%M%S}{path.suffix}")
            shutil.copy2(path, backup)
            path.unlink()
        if store is not None:
            from app.settings.store import SettingsStore

            store._payload = SettingsStore(path)._payload if path is not None else store._payload
            store._save()
        if self.theme_manager is not None and store is not None:
            self.theme_manager.set_mode(store.appearance())
            self.theme_manager.set_scientific_plot_appearance(store.scientific_plot_appearance())
            self.theme_manager.set_export_plot_background(store.export_plot_background())
        if store is not None:
            self.localizer.set_language(store.language())
        self.maintenance_status.setText(f"Settings were reset. Backup: {backup}" if backup is not None
                                        else "Settings were reset.")

    def _glass_changed(self, *, final: bool) -> None:
        if self.theme_manager is not None:
            self.theme_manager.set_glass_material(
                self.glass_sliders["thickness"].value() / 100.0,
                self.glass_sliders["frost"].value() / 100.0, final=final,
            )

    def _sync_glass(self, thickness: float, frost: float, _final: bool) -> None:
        for key, value in (("thickness", thickness), ("frost", frost)):
            slider = self.glass_sliders[key]
            if not slider.isSliderDown() and slider.value() != round(value * 100):
                slider.blockSignals(True)
                slider.setValue(round(value * 100))
                slider.blockSignals(False)
                slider.update()

    def _sync_plot_appearance(self, *_args) -> None:
        for combo, value in ((self.scientific_plot_combo, self.theme_manager.scientific_plot_appearance),
                             (self.export_plot_combo, self.theme_manager.export_plot_background)):
            index = combo.findData(value)
            if index >= 0 and index != combo.currentIndex():
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)

    def _english_toggled(self, checked: bool) -> None:
        if checked:
            self.localizer.set_language("en")

    def _chinese_toggled(self, checked: bool) -> None:
        if checked:
            self.localizer.set_language("zh_TW")

    def _set_cpu_threads(self, count: int) -> None:
        from app.core.cpu_threads import apply_cpu_threads

        self.localizer.store.set_cpu_threads(count)
        apply_cpu_threads(count)

    def _retranslate(self, _language: str) -> None:
        self.setWindowTitle(self.localizer.text("settings.title"))
        self.cpu_threads_label.setText(self.localizer.text("settings.cpu_threads"))
        self.cpu_threads_spin.setToolTip(self.localizer.text("settings.cpu_threads_tip"))
        self.three_d_title.setText(self.localizer.text("settings.three_d"))
        self.shortcuts_page.retranslate()
        self.english.setText(self.localizer.text("language.english"))
        self.traditional_chinese.setText(self.localizer.text("language.traditional_chinese"))
        self.three_d_profile_label.setText(self.localizer.text("settings.three_d_profile"))
        self.three_d_profile_combo.setToolTip(self.localizer.text("settings.three_d_profile_tip"))
        for index in range(self.three_d_profile_combo.count()):
            self.three_d_profile_combo.setItemText(index, self.localizer.text(
                f"settings.profile_{self.three_d_profile_combo.itemData(index)}"))
        self.scientific_plot_label.setText(self.localizer.text("settings.scientific_plot_appearance"))
        self.export_plot_label.setText(self.localizer.text("settings.export_plot_background"))
        self.three_d_export_label.setText(self.localizer.text("settings.three_d_export_style"))
        self.three_d_export_combo.setToolTip(self.localizer.text("settings.three_d_export_style_tip"))
        for index in range(self.three_d_export_combo.count()):
            self.three_d_export_combo.setItemText(index, self.localizer.text(
                f"settings.export_style_{self.three_d_export_combo.itemData(index)}"))
        self.app_icon_group.setTitle(self.localizer.text("settings.app_icon"))
        self.auto_refresh_label.setText(self.localizer.text("settings.auto_refresh"))
        self.net_cache_clear.setText(self.localizer.text("settings.net_cache_clear"))
        self.net_cache_limit_label.setText(self.localizer.text("settings.net_cache_limit"))
        self.net_cache_limit.setToolTip(self.localizer.text("settings.net_cache_limit_tip"))
        self._show_net_cache()
        self.whats_new_button.setText(self.localizer.text("whatsnew.open"))
        self.check_update_button.setText(self.localizer.text("update.check"))
        self.auto_refresh_combo.setToolTip(self.localizer.text("settings.auto_refresh_tip"))
        self._fill_auto_refresh_combo()
        for key in ("thickness", "frost"):
            self.glass_labels[key].setText(self.localizer.text(f"browser.glass_{key}"))
        if self.localizer.language == "en":
            self.traditional_chinese.setText("中文（繁體）「不好好練一下英文」")
            self.about_content.setText(
                "Scientific Data Visualization for Labber HDF5\n\n"
                "Developed by\n戦わずに恋をする\n\n"
                "Co-developed by\n張譯文\n\n© 2026 Jalousie"
            )
        else:
            self.english.setText("English「按下去我欣賞你」")
            self.about_content.setText(
                "Labber HDF5 科學資料視覺化\n\n"
                "開發者\n戦わずに恋をする\n\n"
                "共同開發者\n張譯文\n\n© 2026 Jalousie"
            )
        self.data_folder_group.setTitle(self.localizer.text("settings.data_folder"))
        self.data_folder_browse.setText(self.localizer.text("settings.data_folder_browse"))
        self.data_folder_open.setText(self.localizer.text("settings.data_folder_open"))
        self.data_folder_default.setText(self.localizer.text("settings.data_folder_default"))
        self._sync_data_folder()
        self.debug_page.retranslate()
        self.gpu_status.setText(_gpu_status())               # environment facts in this language
        if hasattr(self, "analysis_gpu_last"):
            self.analysis_gpu_last.setText(_analysis_gpu_last(self.localizer))
        self.localizer.retranslate_tree(self)
        if not self.search.text().strip():
            self._fill_nav()                                  # categories and page names in this language
        else:
            self._search_changed(self.search.text())



class _SearchHighlight(QWidget):
    """A soft accent ring around a control found by search; fades in 1.6 s and lets clicks through."""

    def __init__(self, target: QWidget):
        from PySide6.QtCore import QPropertyAnimation
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        parent = target.parentWidget() or target
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        top_left = target.mapTo(parent, target.rect().topLeft()) if parent is not target else target.rect().topLeft()
        self.setGeometry(top_left.x() - 6, top_left.y() - 4, target.width() + 12, target.height() + 8)
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        self._fade = QPropertyAnimation(effect, b"opacity", self)
        self._fade.setDuration(1600)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self._fade.start()

    def paintEvent(self, _event) -> None:  # noqa: N802
        from PySide6.QtGui import QColor, QPainter, QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self.palette().color(self.palette().ColorRole.Link))
        color.setAlphaF(0.85)
        painter.setPen(QPen(color, 2.0))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 7, 7)
        color.setAlphaF(0.12)
        painter.fillRect(self.rect().adjusted(2, 2, -2, -2), color)
        painter.end()


class _BudgetSquares(QWidget):
    """A row of small rounded squares: lit ones are the calculations that may run at once."""

    def __init__(self, total: int, parent=None):
        super().__init__(parent)
        self.total = max(1, int(total))
        self.value = 1
        self.setMinimumHeight(22)

    def set_value(self, value: int) -> None:
        self.value = max(0, min(int(value), self.total))
        self.setToolTip(f"{self.value} / {self.total} ({round(100 * self.value / self.total)} %)")
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        from PySide6.QtGui import QColor, QPainter

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        lit = QColor(self.palette().color(self.palette().ColorRole.Link))
        dim = QColor(self.palette().color(self.palette().ColorRole.Mid))
        size, gap = 12, 4
        x = 0
        for index in range(self.total):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(lit if index < self.value else dim)
            painter.drawRoundedRect(x, 5, size, size, 3, 3)
            x += size + gap
        painter.setPen(self.palette().color(self.palette().ColorRole.WindowText))
        painter.drawText(x + 6, 16, f"{self.value} / {self.total} · {round(100 * self.value / self.total)} %")
        painter.end()


def _gpu_status() -> str:
    """OpenGL availability for 3D (the only part of LabLogViewer that uses the GPU)."""
    try:
        from app.localization import get_localization_manager
        from app.settings.debug_info import collect_debug_values

        localizer = get_localization_manager()
        values = collect_debug_values(localizer)
        return f"{localizer.text('debug.label.3d') if 'debug.label.3d' in getattr(localizer, 'keys', ()) else '3D'}: " \
               f"{values.get('debug.value.3d', '')} · {values.get('debug.value.renderer', '')}"
    except Exception:
        return "OpenGL is checked when the 3D Surface window opens."


def _analysis_gpu_last(localizer=None) -> str:
    """What the analysis process last drew with (written by that process)."""
    from app.core.analysis_gpu import last_used
    from app.localization import get_localization_manager

    localizer = localizer or get_localization_manager()
    zh = getattr(localizer, "language", "en") == "zh_TW"
    info = last_used()
    if not info or not info.get("api"):
        return "目前使用：尚未開啟過 3D" if zh else "In use: 3D has not been opened yet"
    parts = [str(info["api"]), str(info.get("device") or "").strip()]
    return ("目前使用：" if zh else "In use: ") + " · ".join(part for part in parts if part)


_shared_dialog: SettingsDialog | None = None


def show_settings(page: str | None = None, parent=None, localizer: LocalizationManager | None = None,
                  theme_manager: ThemeManager | None = None) -> SettingsDialog:
    """Open the one application-wide Settings dialog from any window."""
    global _shared_dialog
    localizer = localizer or get_localization_manager()
    theme_manager = theme_manager or get_theme_manager()
    dialog = _shared_dialog
    reusable = (dialog is not None and isValid(dialog)
                and dialog.localizer is localizer and dialog.theme_manager is theme_manager)
    if reusable and parent is not None and dialog.parent() is not parent:
        dialog.setParent(parent, dialog.windowFlags())      # stay above the window it was opened from
    if not reusable:
        dialog = SettingsDialog(localizer, parent, theme_manager)
        dialog.setModal(False)
        dialog.destroyed.connect(lambda *_args: _forget(dialog))
        _shared_dialog = dialog
    if page:
        dialog.show_page(page)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


def _forget(dialog) -> None:
    global _shared_dialog
    if _shared_dialog is dialog:
        _shared_dialog = None


def install_settings_menu(window, localizer: LocalizationManager | None = None,
                          theme_manager: ThemeManager | None = None, opener=None, network_opener=None):
    """Top menus "Network Workspace" and "Settings" that open their window directly.

    ``opener(page)`` / ``network_opener()`` replace the local windows (the
    isolated 3D process asks the main process, which owns settings and the
    network session).
    """
    from app.gui.top_menus import install_top_menus

    def settings() -> None:
        if opener is not None:
            opener(None)
        else:
            show_settings(None, window, localizer, theme_manager)

    def network() -> None:
        if network_opener is not None:
            network_opener()
        else:
            from app.gui.network_panel import open_network_panel

            open_network_panel(window)

    from app.gui.help_window import install_f1, open_help

    install_f1(window)                                  # F1: the help page for this window
    return install_top_menus(window, settings=settings, network=network, help=lambda: open_help(window))
