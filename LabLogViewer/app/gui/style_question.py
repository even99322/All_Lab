"""v1.0.11: existing users are moved to Solara once and asked whether to keep it.

New installs start in Solara (Solar Cycle) and are never asked. An existing user whose look was liquid
glass is moved to Solara on the first start after the update (app/settings/store.py) and, once the window
is up, asked: stay with Solara, or go back to the glass look they had. The beginner tutorial will be offered
before this question once it exists (docs/future-requirements.md).
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

BACK_LABELS = {"light": "Back to Light Liquid Glass", "dark": "Back to Dark Liquid Glass",
               "system": "Back to Liquid Glass (Follow System)"}


def ask_style_if_pending(parent, store, theme_manager) -> str | None:
    """Ask once; returns the appearance chosen, or None when nothing was pending."""
    if store is None or not hasattr(store, "style_question_pending") or not store.style_question_pending():
        return None
    previous = store.previous_appearance()
    box = QMessageBox(parent)
    box.setObjectName("styleQuestion")
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("LabLogViewer")
    box.setText("LabLogViewer now has a brand-new interface design: Solara.")
    box.setInformativeText("Keep Solara, or go back to the look you used before? "
                           "You can change it any time in Settings › Appearance.")
    keep = box.addButton("Keep Solara", QMessageBox.ButtonRole.AcceptRole)
    back = box.addButton(BACK_LABELS.get(previous, BACK_LABELS["system"]), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(keep)
    box.exec()
    chosen = store.answer_style_question(box.clickedButton() is not back)
    if box.clickedButton() is back and theme_manager is not None:
        theme_manager.set_mode(chosen)
    return chosen
