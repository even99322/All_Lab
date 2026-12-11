"""v1.1.0 beginner tutorial: light wave, card, Home part on simulated data (2026-12-06)."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen", reason="needs offscreen Qt")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _pump(qapp, ms=200):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)


def _browser(qapp, tmp_path):
    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow

    window = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))
    window.resize(1400, 860)
    window.show()
    _pump(qapp, 300)
    return window


def _wait(qapp, condition, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        _pump(qapp, 50)
    return condition()


def test_teaching_data_is_simulated_and_removed(tmp_path):
    from app.core.labber_parser import load_experiment
    from app.tutorial import data

    root = data.make_database("zh")
    try:
        files = sorted(root.rglob("*.hdf5"))
        assert [f.parent.name for f in files] == ["教學資料"] * 3
        assert {f.stem for f in files} == {data.RESONATOR, data.SWEEP, data.BACKGROUND}
        sweep = load_experiment(str(root / "教學資料" / f"{data.SWEEP}.hdf5"))
        assert sweep is not None
    finally:
        data.remove(root)
    assert not root.exists() and not root.parent.exists()
    data.remove(tmp_path)                                          # never anything outside its temp folder
    assert tmp_path.exists()


def test_home_part_follows_the_clicks_and_restores_the_workspace(qapp, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from app.core import recent_folders
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    before = [e.get("root") for e in recent_folders.entries()]
    tags_file = window.tag_store.storage_path
    tags_before = tags_file.read_text(encoding="utf-8") if tags_file.exists() else None
    try:
        run = tour.start_home(window)
        _pump(qapp, 200)
        root = Path(window.scanner_root)
        assert run.step.key == "welcome" and run.light.hole().isEmpty()
        run.go()
        assert run.step.key == "folder"
        folder = data_folder = tour.data.folder_name(tour.language())
        assert _wait(qapp, lambda: tour._find(window.folder_tree.topLevelItem(0), folder) is not None)
        _pump(qapp, 400)
        assert run.step.key == "folder"                         # the window's own selection does not count
        item = tour._find(window.folder_tree.topLevelItem(0), data_folder)
        viewport = window.folder_tree.viewport()
        spot = window.folder_tree.visualItemRect(item).center()
        assert not run.light.blocks(viewport.mapToGlobal(spot))                  # the target takes the click
        corner = window.mapToGlobal(window.rect().bottomRight() - QPoint(4, 4))
        assert run.light.blocks(corner)                                            # the rest does not
        row = window.data_list.visualItemRect(window.data_list.topLevelItem(0)).center()
        before_rows = [i.text(1) for i in window.data_list.selectedItems()]
        QTest.mouseClick(window.data_list.viewport(), Qt.MouseButton.LeftButton, pos=row)
        assert [i.text(1) for i in window.data_list.selectedItems()] == before_rows    # kept away
        assert run.step.key == "folder"
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=spot)
        assert _wait(qapp, lambda: run.step.key == "data")
        row = window.data_list.visualItemRect(window.data_list.topLevelItem(0)).center()
        QTest.mouseClick(window.data_list.viewport(), Qt.MouseButton.LeftButton, pos=row)
        assert _wait(qapp, lambda: run.step.key == "preview")
        assert not run.card.skip_button.isVisible() and run.card.go_button.isVisible()
        run.back()
        assert run.step.key == "data"
        run.go_to(3)
        run.go()
        assert run.step.key == "tag"
        _item, entry = window._selected_data()                  # the user ticks a tag in the dialog
        database = window._entry_database(entry)
        window.tag_store.set_tags(database, entry.relative_path,
                                  {"Flux"} | window.tag_store.tags_for(database, entry.relative_path))
        assert _wait(qapp, lambda: run.step.key == "tags_panel")
        run.go()
        assert run.step.key == "retrieve"
        run.skip()                                              # searches by the tag for the user
        assert window._active_query is not None
        assert _wait(qapp, lambda: run.step.key == "back")
        run.skip()
        assert window._active_query is None
        assert _wait(qapp, lambda: run.step.key == "debg_open")     # de-background before the Viewer
        run.skip()                                              # opens De-background
        assert _wait(qapp, lambda: run.step.key == "debg_background")
        dialog = window._debackground_dialog
        assert run.light._window is dialog and run.card.anchor is dialog   # the light visits the dialog
        dialog.close()                                          # closed half way: back to opening it
        assert _wait(qapp, lambda: run.step.key == "debg_open")
        assert run.light._window is window and run.card.anchor is window
        run.skip()
        assert _wait(qapp, lambda: run.step.key == "debg_background")
        run.skip()                                              # picks the background
        dialog = window._debackground_dialog
        assert dialog.background_path.endswith(f"{tour.data.BACKGROUND}.hdf5")
        assert _wait(qapp, lambda: run.step.key == "debg_generate")
        assert _wait(qapp, lambda: dialog.generate_button.isEnabled())
        run.skip()                                              # presses Generate
        assert _wait(qapp, lambda: dialog._last_output_path and Path(dialog._last_output_path).is_file(), 30)
        assert run.step.key == "debg_result"
        run.skip()                                              # the result opens in a Viewer
        assert _wait(qapp, lambda: run.step.key == "home_done", 20)
        assert run.context.viewer() is not None                 # the Viewer of the _debg file
        assert run.card.go_button.text() in ("Done", "完成")     # Home alone: the last part
        run.go()                                                # Done
        _pump(qapp, 900)
        assert tour.running() is None
        assert not root.exists()
        assert window.scanner_root is None
        assert "home" in window.localizer.store.tutorial_done()
        assert [e.get("root") for e in recent_folders.entries()] == before   # not in Recent Parent Folders
        assert not any(isinstance(w, type(run.light)) and w.isVisible() for w in window.findChildren(type(run.light)))
        after = tags_file.read_text(encoding="utf-8") if tags_file.exists() else None
        assert after == tags_before                             # the tutorial's tag and search did not stay
    finally:
        window.close()


def test_ending_early_does_not_mark_the_part_done(qapp, tmp_path):
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    try:
        run = tour.start_home(window)
        _pump(qapp, 200)
        root = Path(window.scanner_root)
        run.go()
        run.card.end_button.click()
        _pump(qapp, 900)
        assert tour.running() is None and not root.exists()
        assert "home" not in window.localizer.store.tutorial_done()
    finally:
        window.close()


def test_card_texts_in_both_languages():
    from app.tutorial import tour

    for lang in ("zh", "en"):
        assert set(tour.BUTTONS[lang]) == set(tour.BUTTONS["en"])
    import re

    for key in ("zh", "en"):
        for value in tour.BUTTONS[key].values():
            has_cjk = bool(re.search(r"[一-鿿]", value))
            assert has_cjk == (key == "zh"), value


def test_help_rail_carries_the_tutorial_button(qapp, monkeypatch):
    """v1.1.0 (2026-12-06): the tutorial starts from the Help rail (second button, under All topics); the
    guides themselves carry no tutorial button any more."""
    from PySide6.QtWidgets import QPushButton

    from app.gui import help_window
    from app.gui.help_window import HelpWindow
    from app.localization import get_localization_manager
    from app.tutorial import tour

    started = []
    monkeypatch.setattr(tour, "start_from_anywhere", lambda closing=None: started.append(closing))
    window = HelpWindow(get_localization_manager())
    try:
        window.show()
        _pump(qapp, 200)
        rail = [w for w in window.rail.findChildren(help_window.RailButton)]
        rail.sort(key=lambda w: w.y())
        assert rail[1] is window.tutorial_button and rail[0] is window.home_button
        assert window.tutorial_button.toolTip()
        window.tutorial_button.click()
        assert len(started) == 1
        window.folder_mode.open_article("getting-started")
        _pump(qapp, 600)
        assert not any(hasattr(c, "action_rect") for c in window.folder_mode.stack.cards)
        window.set_mode("list")
        window.show_article("getting-started")
        assert window.article_page.findChild(QPushButton, "helpStartTutorial") is None
    finally:
        window.close()


def test_settings_about_has_the_tutorial_button_last_in_the_help_box(qapp, monkeypatch):
    from PySide6.QtWidgets import QLabel, QPushButton

    from app.localization import get_localization_manager
    from app.settings.dialog import show_settings
    from app.tutorial import tour

    started = []
    monkeypatch.setattr(tour, "start_from_anywhere", lambda closing=None: started.append(closing))
    dialog = show_settings("about", None, get_localization_manager(), None)
    try:
        _pump(qapp, 300)
        button = dialog.findChild(QPushButton, "aboutTutorial")
        logo = dialog.findChild(QLabel, "aboutLogo")
        assert button is not None and logo is not None
        # 2026-12-09: plain buttons under the logo with What's New, Check for updates and Licences; tutorial last
        assert button.parentWidget() is dialog.help_box
        bottom = button.mapTo(dialog, button.rect().topLeft()).y()
        for other in (dialog.whats_new_button, dialog.check_update_button, dialog.license_button):
            assert other.parentWidget().parentWidget() is dialog.help_box
            assert bottom > other.mapTo(dialog, other.rect().bottomLeft()).y()
        assert bottom > logo.mapTo(dialog, logo.rect().bottomLeft()).y()
        box = dialog.help_box                                  # the buttons sit under the logo
        box_left = box.mapTo(dialog, box.rect().topLeft())
        logo_centre = logo.mapTo(dialog, logo.rect().center()).x()
        assert box_left.y() > logo.mapTo(dialog, logo.rect().bottomLeft()).y()
        assert box_left.x() <= logo_centre <= box_left.x() + box.width()
        text = dialog.about_content                            # the last button ends level with "© 2026 …"
        assert abs(button.mapTo(dialog, button.rect().bottomLeft()).y()
                   - text.mapTo(dialog, text.rect().bottomLeft()).y()) <= 3
        button.click()
        assert len(started) == 1
    finally:
        dialog.close()


def test_only_a_new_install_is_asked(tmp_path):
    from app.settings.store import SettingsStore

    new = SettingsStore(tmp_path / "new" / "settings.json")
    assert not new.tutorial_asked()                       # a new install: the tutorial pops up once
    old_path = tmp_path / "old" / "settings.json"
    old_path.parent.mkdir()
    old_path.write_text('{"general": {"language": "en"}}', encoding="utf-8")
    assert SettingsStore(old_path).tutorial_asked()       # an existing user: never asked


def test_asked_once(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    store = window.localizer.store
    try:
        store._payload["general"].pop("tutorial_asked", None)
        monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)          # "Later"
        assert tour.ask_first_time(window, store) is False
        assert store.tutorial_asked()
        called = []
        monkeypatch.setattr(QMessageBox, "exec", lambda self: called.append(1))
        assert tour.ask_first_time(window, store) is False and not called   # not asked again
    finally:
        window.close()


def _click_on_exec(monkeypatch, text):
    """QMessageBox.exec clicks the button showing ``text`` (None: nothing clicked)."""
    from PySide6.QtWidgets import QMessageBox

    seen = []

    wanted = text if isinstance(text, (list, tuple)) else [text]

    def run(self):
        seen.append({b.text() for b in self.buttons()})
        for button in self.buttons():
            if button.text() in wanted:
                button.click()
                break
        return 0

    monkeypatch.setattr(QMessageBox, "exec", run)
    return seen


@pytest.mark.parametrize("ui", ["en", "zh_TW"])
def test_language_choice_is_written_in_its_own_language(qapp, tmp_path, monkeypatch, ui):
    from app.localization import get_localization_manager
    from app.tutorial import tour

    manager = get_localization_manager()
    before = manager.language
    manager.set_language(ui)
    window = _browser(qapp, tmp_path)
    try:
        seen = _click_on_exec(monkeypatch, tour.EN_CHOICE)
        assert tour.choose_language(window) == "en"
        assert {"中文介紹", "English introduction"} <= seen[0]          # never translated
        _click_on_exec(monkeypatch, tour.ZH_CHOICE)
        assert tour.choose_language(window) == "zh"
        _click_on_exec(monkeypatch, None)
        assert tour.choose_language(window) is None                    # cancelled
    finally:
        window.close()
        manager.set_language(before)


@pytest.mark.parametrize("ui, lang", [("en", "zh"), ("zh_TW", "en")])
def test_tutorial_speaks_its_language_and_the_interface_keeps_its_own(qapp, tmp_path, ui, lang):
    import re

    from app.localization import get_localization_manager
    from app.tutorial import tour

    manager = get_localization_manager()
    before = manager.language
    manager.set_language(ui)
    window = _browser(qapp, tmp_path)
    try:
        title_before = window.data_group.title()
        run = tour.start_home(window, lang)
        _pump(qapp, 300)
        run.go()
        manager.retranslate_tree(window)                               # a full retranslation leaves the card alone
        _pump(qapp, 100)
        chinese = lambda text: bool(re.search(r"[一-鿿]", text))   # noqa: E731
        texts = [run.card.title.text(), run.card.body.text(), run.card.back_button.text(),
                 run.card.end_button.text()]
        assert all(chinese(t) == (lang == "zh") for t in texts), texts
        assert window.data_group.title() == title_before               # the interface did not change language
        assert manager.language == ui
        folder = tour.data.folder_name(lang)
        assert _wait(qapp, lambda: window.folder_tree.topLevelItemCount() > 0
                     and tour._find(window.folder_tree.topLevelItem(0), folder) is not None)
        run.end(False)
        _pump(qapp, 900)
    finally:
        window.close()
        manager.set_language(before)


def test_first_start_welcome_starts_in_the_chosen_language(qapp, tmp_path, monkeypatch):
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    store = window.localizer.store
    try:
        store._payload["general"]["tutorial_asked"] = False
        seen = _click_on_exec(monkeypatch, tour.ZH_CHOICE)
        assert tour.ask_first_time(window, store) is True
        assert {"中文介紹", "English introduction"} <= seen[0]
        run = tour.running()
        assert run is not None and run.lang == "zh"
        run.end(False)
        _pump(qapp, 900)
    finally:
        window.close()


def test_help_and_settings_ask_the_language_first(qapp, tmp_path, monkeypatch):
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    try:
        _click_on_exec(monkeypatch, None)                              # cancelled: nothing starts
        assert tour.start_from_anywhere() is None and tour.running() is None
        seen = _click_on_exec(monkeypatch, [tour.EN_CHOICE, "Home"])      # the language, then where to start
        run = tour.start_from_anywhere()
        assert run is not None and run.lang == "en" and len(seen) == 2
        assert {s.part for s in run.steps} == {"home"}
        run.end(False)
        _pump(qapp, 900)
    finally:
        window.close()


def test_buttons_named_in_the_cards_follow_the_interface(qapp):
    from app.localization import get_localization_manager
    from app.tutorial import tour

    manager = get_localization_manager()
    before = manager.language
    try:
        manager.set_language("zh_TW")
        assert tour.fill("press {generate}") == "press 產生"
        manager.set_language("en")
        assert tour.fill("按 {generate}") == "按 Generate"
    finally:
        manager.set_language(before)


def test_debackground_checks_are_in_chinese(tmp_path):
    """2026-12-06: every compatibility line (passing and failing) and the progress texts have Chinese."""
    import re

    import numpy as np

    from app.core import debackground as debg
    from app.core.labber_convert import Chan, Sweep, write_labber_builtin
    from app.localization.manager import translate_text
    from app.tutorial import data

    chinese = lambda text: bool(re.search(r"[一-鿿]", text))   # noqa: E731
    root = data.make_database("en")
    try:
        folder = root / data.folder_name("en")
        sweep, background = folder / f"{data.SWEEP}.hdf5", folder / f"{data.BACKGROUND}.hdf5"
        f = np.linspace(4.0e9, 6.0e9, 201)                                # another grid: every check fails
        other = write_labber_builtin(Sweep("other", [], [Chan("VNA - S21", "", np.ones(f.size, complex), "VNA",
                                                              "Frequency", "Hz", f)]), tmp_path / "other.hdf5")
        details = []
        for pair in ((sweep, background), (sweep, other), (background, sweep)):
            details += [c.detail for c in debg.inspect_debackground(*pair).checks]
        details += ["Validating Target and Background…", "Copying Target HDF5…", "Dividing complex S-parameter traces…",
                    "Verifying Labber output…", "Publishing completed HDF5…", "De-background completed.",
                    "Output already exists: /x/y_debg.hdf5", "De-background failed: disk full"]
        skip = {"VNA - S21"}                                                 # a channel name stays as it is
        missing = [d for d in details if d not in skip and not chinese(translate_text(d, "zh_TW"))]
        assert missing == []
    finally:
        data.remove(root)


def _play(qapp, run, until: str, seconds: float = 60.0):
    """Skip / Next through the steps up to ``until`` (the steps a user would do, done for them)."""
    end = time.monotonic() + seconds
    while run.step is not None and run.step.key != until and time.monotonic() < end:
        before = run.index
        if run.step.button:
            run.go()
        else:
            run.skip()
        _wait(qapp, lambda: run._ended or run.index != before, 30)
    return run.step is not None and run.step.key == until


def test_viewer_fitting_and_3d_parts(qapp, tmp_path):
    """Viewer, fitting and 3D played on their own (the de-backgrounded file and its Viewer are made for them),
    one part after the other; every saved setting is back afterwards."""
    from app.core.data_location import state_path
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    views = state_path("named_views.json")
    views_before = views.read_text(encoding="utf-8") if views.exists() else None
    try:
        run = tour.start(window, "en", ["viewer", "fitting", "three_d"])
        assert _wait(qapp, lambda: run.step is not None and run.step.key == "v_intro", 30)
        viewer = run.context.viewer()
        assert viewer is not None and run.light._window is viewer
        assert _play(qapp, run, "v_formula")
        run.skip()
        assert _wait(qapp, lambda: viewer._pane_states[viewer._active_pane_id].formula_enabled)
        assert _play(qapp, run, "v_pane_transform")
        assert viewer._active_pane_id == 2
        assert _play(qapp, run, "viewer_done")
        assert "Fitting" in run.card.go_button.text()          # the next part is named
        assert "viewer" in window.localizer.store.tutorial_done()
        run.go()
        assert _play(qapp, run, "f_fit")
        run.skip()
        fit = next(iter(viewer._yig_fitting_windows.values()))
        assert _wait(qapp, lambda: fit.fit_controller.fit_result is not None, 60)
        assert _play(qapp, run, "f_phase", 60)
        assert _wait(qapp, lambda: bool(fit.fit_controller.batch.records)
                     and fit.btn_batch.isEnabled(), 120)       # the continuous fit ran
        assert _play(qapp, run, "fitting_done", 60)
        run.go()
        assert _play(qapp, run, "three_d_done")
        assert run.card.go_button.text() == "Done"
        run.go()
        _pump(qapp, 900)
        from shiboken6 import isValid

        assert tour.running() is None and not (isValid(viewer) and viewer.isVisible())   # its windows closed
        assert {"viewer", "fitting", "three_d"} <= set(window.localizer.store.tutorial_done())
        after = views.read_text(encoding="utf-8") if views.exists() else None
        assert after == views_before                           # the view preset saved in the tutorial is gone
    finally:
        window.close()


def test_choose_parts_marks_the_parts_done(qapp, tmp_path, monkeypatch):
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    try:
        window.localizer.store.mark_tutorial_done("home")
        seen = _click_on_exec(monkeypatch, "Viewer")
        assert tour.choose_parts(window, "en") == ["viewer"]
        assert "Home (done)" in seen[0] and "Everything from the start" in seen[0]
        _click_on_exec(monkeypatch, "從頭全部")
        assert tour.choose_parts(window, "zh") == list(tour.PART_ORDER)
        _click_on_exec(monkeypatch, None)
        assert tour.choose_parts(window, "en") is None
    finally:
        window.close()


_LIGHT_ABOVE_SCRIPT = r"""
import ctypes, sys
from ctypes import wintypes
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget
app = QApplication(sys.argv[:1])
from app.tutorial.lightwave import LightWave
win = QWidget(); win.resize(600, 400); lay = QVBoxLayout(win); button = QPushButton("target"); lay.addWidget(button)
win.show(); app.processEvents()
light = LightWave(win); light.point_at(button); app.processEvents()
win.raise_(); win.activateWindow()                       # every tutorial step raises the window under the light
for _ in range(20): app.processEvents()
u = ctypes.windll.user32
u.GetWindow.restype = wintypes.HWND
order, me = [], ctypes.windll.kernel32.GetCurrentProcessId()
@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def each(h, _):
    pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value == me and u.IsWindowVisible(h): order.append(int(h or 0))
    return True
u.EnumWindows(each, 0)
w, l = int(win.winId()), int(light.winId())
print("light_above", int(l in order and w in order and order.index(l) < order.index(w)))
print("owned_by_window", int(int(u.GetWindow(l, 4) or 0) == w))
light.stop()
"""


def test_light_stays_above_its_window_on_windows(tmp_path):
    """Windows: the light (particle rings, dimming) was a parentless tool window — raising the window under it
    (every step does) covered it, so the tutorial showed its card with no light. Owned by the window it stays above."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    if sys.platform != "win32":
        pytest.skip("Windows window stacking")
    script = tmp_path / "light_above.py"
    script.write_text(_LIGHT_ABOVE_SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "windows"}
    result = subprocess.run([sys.executable, str(script), str(Path(__file__).resolve().parents[1])],
                            capture_output=True, text=True, timeout=60, env=env)
    lines = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
    assert lines.get("owned_by_window") == "1", result.stdout + result.stderr
    assert lines.get("light_above") == "1", result.stdout + result.stderr
