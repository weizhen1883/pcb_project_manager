import subprocess
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QPushButton, QTabWidget

from pcb_project_manager.config_store import ConfigStore
from pcb_project_manager.models import AppSettings, ProjectConfig
from pcb_project_manager.services.git_service import (
    ForcePushRequiredError,
    GitCommandError,
    GitCommandResult,
)
from pcb_project_manager.ui import main_window as main_window_module
from pcb_project_manager.ui.main_window import MainWindow


def _button_texts(window: MainWindow) -> set[str]:
    return {button.text() for button in window.findChildren(QPushButton)}


def _action_texts(window: MainWindow) -> set[str]:
    return {action.text() for action in window.findChildren(QAction)}


def test_main_window_renders_project_list_without_blocking(qtbot, tmp_path) -> None:
    settings = AppSettings(
        workspace=str(tmp_path / "workspace"),
        ssh_key_path=str(tmp_path / "id_ed25519"),
        git_user_name="PCB Engineer",
        git_user_email="pcb@example.invalid",
        projects=[ProjectConfig("Power Board", "git@github.com:example/power-board.git")],
    )
    window = MainWindow(settings, ConfigStore(tmp_path / "settings.json"))
    qtbot.addWidget(window)

    window.show()
    qtbot.waitUntil(lambda: window.project_tree.topLevelItemCount() == 1)

    available_height = window.screen().availableGeometry().height()
    expected_height = min(
        window.DEFAULT_HEIGHT,
        max(window.MINIMUM_HEIGHT, available_height - 40),
    )
    assert window.minimumWidth() == 980
    assert window.minimumHeight() == 780
    assert window.height() == expected_height
    assert window.log_dock.objectName() == "diagnosticDock"
    assert window.log_dock.minimumHeight() == 140
    assert window.dockWidgetArea(window.log_dock) == Qt.BottomDockWidgetArea

    item = window.project_tree.topLevelItem(0)
    assert item.text(0) == "Power Board"
    assert item.text(1) == "未下载"
    window.project_tree.setCurrentItem(item)

    assert window.commit_push_button.text() == "Commit && Push"
    assert window.commit_push_button.accessibleName() == "Commit & Push"
    assert window.update_button.text() == "更新到最新 devel（Fetch + Rebase）"
    assert window.findChild(QTabWidget) is None
    assert not hasattr(window, "tabs")
    assert not hasattr(window, "preview_widget")
    assert window.version_control_workspace.objectName() == "versionControlWorkspace"
    assert window.version_control_workflow.objectName() == "versionControlWorkflow"
    assert [step.objectName() for step in window.workflow_steps] == [
        "workflowStep1",
        "workflowStep2",
        "workflowStep3",
    ]
    assert [title.text() for title in window.workflow_step_titles] == [
        "1  下载到本机（Clone）",
        "2  开始新工作",
        "3  Commit & Push",
    ]
    assert window.project_status_summary.objectName() == "projectStatusSummary"
    assert window.project_state_value.text() == "未下载"
    assert window.project_branch_value.text() == "—"
    assert window.project_sync_value.text() == "—"
    assert window.project_path_value.text() == "Power-Board"
    assert window.project_path_value.toolTip() == str(tmp_path / "workspace" / "Power-Board")
    assert window.history_widget.parentWidget() is window.history_group
    assert window.history_group.minimumHeight() >= 170
    assert "仅推送已有 Git 版本" not in _button_texts(window)
    assert "中止有冲突的更新" not in _button_texts(window)
    assert "批量推送已有 Feature" not in _action_texts(window)
    assert not hasattr(window, "publish_button")
    assert not hasattr(window, "abort_button")
    assert window.history_widget.history_tree.topLevelItemCount() == 0
    assert window.history_widget.status_label.text() == "项目尚未下载，暂无 History。"


def test_force_push_requires_an_explicit_warning_confirmation(qtbot, tmp_path, monkeypatch) -> None:
    window = MainWindow(
        AppSettings(workspace=str(tmp_path / "workspace")),
        ConfigStore(tmp_path / "settings.json"),
    )
    qtbot.addWidget(window)
    captured = {}

    def decline(parent, title, message):
        captured.update(parent=parent, title=title, message=message)
        return False

    monkeypatch.setattr(main_window_module, "ask_yes_no", decline)
    required = ForcePushRequiredError(
        "confirmation required", details={"branch": "feature/power-board"}
    )

    assert not window._confirm_force_push(required)
    assert captured["parent"] is window
    assert captured["title"] == "需要 Force Push 确认"
    assert "feature/power-board" in captured["message"]
    assert "如果远端在 Fetch 后被其他人修改" in captured["message"]


def test_git_authentication_error_explains_the_selected_ssh_key() -> None:
    result = GitCommandResult(
        argv=("git", "clone"),
        cwd=None,
        returncode=128,
        stdout="",
        stderr="git@github.com: Permission denied (publickey).",
    )

    message = MainWindow._friendly_error(GitCommandError("clone failed", result=result))

    assert message.startswith("GitHub SSH 身份验证失败")
    assert "有权访问此仓库的 GitHub 账号" in message


def test_missing_or_inaccessible_github_repository_has_a_specific_error() -> None:
    result = GitCommandResult(
        argv=("git", "clone"),
        cwd=None,
        returncode=128,
        stdout="",
        stderr="ERROR: Repository not found.",
    )

    message = MainWindow._friendly_error(GitCommandError("clone failed", result=result))

    assert message.startswith("GitHub 找不到该仓库")
    assert "SSO 授权" in message


def test_cloned_project_status_and_refs_finish_loading(qtbot, tmp_path, monkeypatch) -> None:
    workspace = tmp_path / "workspace"
    repository = workspace / "controller"
    repository.mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repository, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "PCB Test"],
        cwd=repository,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "pcb@example.invalid"],
        cwd=repository,
        check=True,
        capture_output=True,
    )
    (repository / "board.txt").write_text("board\n", encoding="utf-8")
    subprocess.run(["git", "add", "board.txt"], cwd=repository, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"], cwd=repository, check=True, capture_output=True
    )

    project = ProjectConfig(
        "Controller", "git@github.com:example/controller.git", folder="controller"
    )
    settings = AppSettings(
        workspace=str(workspace),
        ssh_key_path=str(tmp_path / "id_ed25519"),
        git_user_name="PCB Engineer",
        git_user_email="pcb@example.invalid",
        projects=[project],
    )
    window = MainWindow(settings, ConfigStore(tmp_path / "settings.json"))
    qtbot.addWidget(window)
    list_branches = window._git.list_branches

    def slow_list_branches(*args, **kwargs):
        # Reproduce Windows scheduling: the startup refresh fires while refs are loading.
        time.sleep(0.25)
        return list_branches(*args, **kwargs)

    monkeypatch.setattr(window._git, "list_branches", slow_list_branches)
    window.show()
    window.project_tree.setCurrentItem(window.project_tree.topLevelItem(0))

    qtbot.waitUntil(
        lambda: (
            window._active_jobs == 0
            and project.project_id in window._status_cache
            and window._refs_loaded_for == project.project_id
            and window.history_widget.history_tree.topLevelItemCount() == 1
        ),
        timeout=15000,
    )

    assert window.ref_combo.count() >= 1
    assert window.project_tree.topLevelItem(0).text(2) == "main"
    assert window.findChild(QTabWidget) is None
    assert window.project_state_value.text() == "正常"
    assert window.project_branch_value.text() == "main"
    assert window.project_sync_value.text() == "未关联远程"
    assert window.project_path_value.text() == "controller"
    assert window.project_path_value.toolTip() == str(repository)
    assert window.history_widget.parentWidget() is window.history_group

    history = window.history_widget.history_tree
    assert [history.headerItem().text(index) for index in range(history.columnCount())] == [
        "时间",
        "作者",
        "说明",
        "分支 / Tag",
        "Commit",
    ]
    entry = history.topLevelItem(0)
    assert entry.text(1) == "PCB Test"
    assert entry.text(2) == "initial"
    assert "main" in entry.text(3)
    assert entry.text(4)
    assert entry.toolTip(4).startswith(entry.text(4))
    assert window.history_widget.status_label.text() == "最近 1 条提交（最新在前）"
