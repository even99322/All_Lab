"""v1.1.0 polish: settings rows, About buttons, automatic "New" help group, text zoom guard."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _form_row_visible(widget) -> bool:
    from PySide6.QtWidgets import QFormLayout

    form = widget.parentWidget().layout()
    assert isinstance(form, QFormLayout)
    row, _role = form.getItemPosition(form.indexOf(widget))
    return form.isRowVisible(row)


def test_hidden_style_rows_leave_no_gap(qapp):
    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog

    dialog = SettingsDialog(initialize_localization(qapp))
    dialog._sync_appearance("solar")
    assert not _form_row_visible(dialog.backdrop_plots_check)        # the empty-label rows go too
    assert not _form_row_visible(dialog.glass_quality_combo)
    assert _form_row_visible(dialog.density_combo)
    dialog._sync_appearance("dark")
    assert _form_row_visible(dialog.backdrop_plots_check) and not _form_row_visible(dialog.density_combo)
    dialog.close()


def test_notes_take_the_field_width(qapp):
    from PySide6.QtWidgets import QFormLayout, QSizePolicy

    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog

    dialog = SettingsDialog(initialize_localization(qapp))
    forms = dialog.findChildren(QFormLayout)
    assert forms and all(f.fieldGrowthPolicy() == QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow for f in forms)
    assert dialog.backdrop_status.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
    dialog.close()


def test_licences_sit_beside_check_for_updates(qapp):
    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog

    dialog = SettingsDialog(initialize_localization(qapp))
    row = dialog.check_update_button.parentWidget().layout()          # one wrapping row of buttons
    widgets = [row.itemAt(i).widget() for i in range(row.count())]
    assert widgets == [dialog.whats_new_button, dialog.check_update_button, dialog.license_button]
    dialog.close()


def test_new_group_follows_the_version():
    from app.gui.help_content import all_articles, home_group_id, load_index

    index = load_index("1.1.0")
    new = next(g for g in index["groups"] if g.get("auto") == "new_in")
    ids = [a["id"] for a in new["articles"]]
    assert ids and "three-d" in ids
    for entry in new["articles"]:                                    # every card also lives in its own topic
        assert entry["home"] == home_group_id(entry["id"], index) and entry["home"] != new["id"]
    assert len({a["id"] for a in all_articles(index)}) == len(all_articles(index))
    later = load_index("1.1.3")                                      # 1.1.1 and 1.1.2 have their own New cards
    assert not any(g.get("auto") == "new_in" for g in later["groups"])  # gone by itself next version
    assert {a["id"] for a in all_articles(later)} == {a["id"] for a in all_articles(index)}


def test_ctrl_wheel_scrolls_text_without_zooming(qapp):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication, QTextBrowser

    from app.gui.text_zoom_guard import install_text_zoom_guard

    install_text_zoom_guard(qapp)
    view = QTextBrowser()
    view.setPlainText("\n".join(f"line {n}" for n in range(400)))
    view.resize(300, 200)
    view.show()
    qapp.processEvents()
    size = view.font().pointSizeF()
    event = QWheelEvent(QPointF(50, 50), QPointF(50, 50), QPoint(0, 0), QPoint(0, -120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase,
                        False)
    QApplication.sendEvent(view.viewport(), event)
    qapp.processEvents()
    assert view.font().pointSizeF() == size
    assert view.verticalScrollBar().value() > 0                      # it scrolled instead
    view.close()
