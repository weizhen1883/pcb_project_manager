import os

import pytest

# Must be set before any PySide6 module creates a QApplication on headless CI.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def reset_application_language():
    from pcb_project_manager.i18n import set_language

    set_language("zh_CN")
    yield
    set_language("zh_CN")
