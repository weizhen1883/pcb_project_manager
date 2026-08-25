from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from pcb_project_manager import __version__
from pcb_project_manager.config_store import ConfigStore, default_config_dir
from pcb_project_manager.i18n import current_language, set_language, tr
from pcb_project_manager.models import AppSettings
from pcb_project_manager.ui.main_window import MainWindow
from pcb_project_manager.ui.style import APP_STYLE


def _configure_logging() -> None:
    try:
        directory = default_config_dir() / "logs"
        directory.mkdir(parents=True, exist_ok=True)
        log_path: Optional[Path] = directory / "application.log"
    except OSError:
        log_path = None
    handlers = [logging.StreamHandler()]
    if log_path is not None:
        try:
            handlers.append(logging.FileHandler(log_path, encoding="utf-8"))
        except OSError:
            pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_logging()
    QCoreApplication.setOrganizationName("Nirva")
    QCoreApplication.setApplicationName("PCB Project Manager")
    QCoreApplication.setApplicationVersion(__version__)

    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)

    store = ConfigStore()
    try:
        settings = store.load()
    except ValueError as exc:
        QMessageBox.warning(
            None,
            tr("配置文件需要修复"),
            tr(
                "{error}\n\n应用将使用空配置启动；保存设置后会写入新配置。",
                error=exc,
            ),
        )
        settings = AppSettings(language=current_language())

    set_language(settings.language)
    app.setApplicationDisplayName(tr("PCB 项目管家"))

    window = MainWindow(settings, store)
    window.show()
    return app.exec()
