from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QMessageBox, QWidget

from pcb_project_manager.i18n import tr


def ask_yes_no(parent: Optional[QWidget], title: str, message: str) -> bool:
    dialog = QMessageBox(QMessageBox.Question, title, message, QMessageBox.NoButton, parent)
    yes_button = dialog.addButton(QMessageBox.Yes)
    no_button = dialog.addButton(QMessageBox.No)
    yes_button.setText(tr("是"))
    no_button.setText(tr("否"))
    dialog.setDefaultButton(no_button)
    dialog.exec()
    return dialog.clickedButton() is yes_button
