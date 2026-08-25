import ast
from pathlib import Path
from string import Formatter

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox, QPushButton, QTabWidget

from pcb_project_manager.config_store import ConfigStore
from pcb_project_manager.i18n import (
    _ENGLISH,
    current_language,
    normalize_language,
    set_language,
    tr,
)
from pcb_project_manager.models import AppSettings, ProjectConfig
from pcb_project_manager.ui.main_window import MainWindow
from pcb_project_manager.ui.settings_dialog import SettingsDialog


def _fields(value: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(value) if name is not None and name != ""}


def test_language_normalization_and_translation_fallback() -> None:
    for alias in ("en", "en-US", "en_US", "en-GB"):
        assert normalize_language(alias) == "en"
    for alias in ("zh", "zh-CN", "zh_CN", "zh-Hans"):
        assert normalize_language(alias) == "zh_CN"
    for invalid in (None, "", "fr", 123):
        assert normalize_language(invalid) == "zh_CN"

    set_language("en")
    assert current_language() == "en"
    assert tr("工作区：{workspace}", workspace="/pcb") == "Workspace: /pcb"
    assert tr("catalog-miss") == "catalog-miss"


def test_english_catalog_preserves_named_placeholders() -> None:
    for source, translated in _ENGLISH.items():
        assert _fields(source) == _fields(translated), source


def test_translation_catalog_matches_runtime_strings() -> None:
    source_root = Path(__file__).resolve().parents[1] / "src"
    used: set[str] = set()
    for path in source_root.rglob("*.py"):
        if path.name == "i18n.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                continue
            used.add(node.args[0].value)

    assert used == set(_ENGLISH)


def test_english_main_window_and_settings_dialog(qtbot, tmp_path) -> None:
    set_language("en")
    settings = AppSettings(
        workspace=str(tmp_path / "workspace"),
        ssh_key_path=str(tmp_path / "id_ed25519"),
        language="en",
        projects=[ProjectConfig("Power Board", "git@github.com:example/power.git")],
    )
    window = MainWindow(settings, ConfigStore(tmp_path / "settings.json"))
    qtbot.addWidget(window)

    assert window.windowTitle() == "PCB Project Manager"
    assert window.project_tree.headerItem().text(0) == "Project"
    assert window.project_tree.topLevelItem(0).text(1) == "Not Cloned"
    assert window.commit_push_button.text() == "Commit && Push"
    assert window.commit_push_button.accessibleName() == "Commit & Push"
    assert window.update_button.text() == "Update onto Latest devel (Fetch + Rebase)"
    assert not hasattr(window, "publish_button")
    assert not hasattr(window, "abort_button")
    button_texts = {button.text() for button in window.findChildren(QPushButton)}
    assert "Push Existing Git Versions" not in button_texts
    assert "Abort Conflicted Update" not in button_texts
    action_texts = {action.text() for action in window.findChildren(QAction)}
    assert "Push Existing Features" not in action_texts

    assert window.findChild(QTabWidget) is None
    assert not hasattr(window, "tabs")
    assert not hasattr(window, "preview_widget")
    assert window.version_control_workspace.objectName() == "versionControlWorkspace"
    assert window.version_control_workflow.title() == "Common Actions"
    assert [step.objectName() for step in window.workflow_steps] == [
        "workflowStep1",
        "workflowStep2",
        "workflowStep3",
    ]
    assert [title.text() for title in window.workflow_step_titles] == [
        "1  Clone to This Computer",
        "2  Start New Work",
        "3  Commit & Push",
    ]
    window.project_tree.setCurrentItem(window.project_tree.topLevelItem(0))
    assert window.project_state_value.text() == "Not Cloned"
    assert window.project_branch_value.text() == "—"
    assert window.project_sync_value.text() == "—"
    assert window.history_widget.parentWidget() is window.history_group
    history = window.history_widget.history_tree
    assert [history.headerItem().text(index) for index in range(history.columnCount())] == [
        "Time",
        "Author",
        "Message",
        "Branch / Tag",
        "Commit",
    ]
    assert window.history_widget.status_label.text() == (
        "The project is not cloned, so History is unavailable."
    )

    dialog = SettingsDialog(settings, window)
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Workspace and SSH Settings"
    assert isinstance(dialog.language_combo, QComboBox)
    assert [dialog.language_combo.itemText(i) for i in range(dialog.language_combo.count())] == [
        "简体中文",
        "English",
    ]
    assert dialog.language_combo.currentData() == "en"


def test_settings_dialog_applies_selected_language(qtbot) -> None:
    settings = AppSettings(language="zh_CN")
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    dialog.language_combo.setCurrentIndex(dialog.language_combo.findData("en"))

    dialog.apply_to(settings)

    assert settings.language == "en"
