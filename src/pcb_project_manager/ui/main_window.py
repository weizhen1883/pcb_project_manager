from __future__ import annotations

import copy
import logging
import os
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDockWidget,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pcb_project_manager.config_store import ConfigStore
from pcb_project_manager.i18n import tr
from pcb_project_manager.models import AppSettings, ProjectConfig
from pcb_project_manager.services.git_service import (
    CommitFailedError,
    DirtyWorkingTreeError,
    ForcePushRequiredError,
    GitService,
    GitServiceError,
    PushFailedError,
    RemoteMismatchError,
    WorkingTreeChangedError,
    normalize_github_ssh_url,
)
from pcb_project_manager.services.ssh_service import SshService
from pcb_project_manager.ui.commit_dialog import CommitDialog
from pcb_project_manager.ui.dialog_helpers import ask_yes_no
from pcb_project_manager.ui.history_widget import HistoryWidget
from pcb_project_manager.ui.project_dialog import ProjectDialog
from pcb_project_manager.ui.settings_dialog import SettingsDialog
from pcb_project_manager.ui.workers import Worker

LOGGER = logging.getLogger(__name__)
PROJECT_ID_ROLE = Qt.UserRole + 1


def _value(obj: object, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


class MainWindow(QMainWindow):
    DEFAULT_WIDTH = 1240
    DEFAULT_HEIGHT = 880
    MINIMUM_WIDTH = 980
    MINIMUM_HEIGHT = 780

    def __init__(self, settings: AppSettings, store: ConfigStore) -> None:
        super().__init__()
        self.settings = settings
        self.store = store
        self._thread_pool = QThreadPool.globalInstance()
        self._workers: set = set()
        self._status_cache: Dict[str, object] = {}
        self._refs_loaded_for = ""
        self._history_loaded_for = ""
        self._active_jobs = 0
        self._git = self._new_git_service()

        self.setWindowTitle(tr("PCB 项目管家"))
        self.setMinimumSize(self.MINIMUM_WIDTH, self.MINIMUM_HEIGHT)
        target_height = self.DEFAULT_HEIGHT
        screen = QApplication.primaryScreen()
        if screen is not None:
            target_height = min(
                target_height,
                max(self.MINIMUM_HEIGHT, screen.availableGeometry().height() - 40),
            )
        self.resize(self.DEFAULT_WIDTH, target_height)
        self._build_ui()
        QTimer.singleShot(0, self._set_initial_dock_sizes)
        self._configure_auto_update()
        self._rebuild_project_tree()

        if not self.settings.workspace or not self.settings.ssh_key_path:
            QTimer.singleShot(100, self.open_settings)
        else:
            QTimer.singleShot(150, self.refresh_statuses)

    def _new_git_service(self) -> GitService:
        environment: Dict[str, str] = {"GIT_TERMINAL_PROMPT": "0"}
        if self.settings.ssh_key_path:
            key = Path(self.settings.ssh_key_path).expanduser()
            if key.is_file():
                environment.update(SshService.git_environment(key))
        if self.settings.git_user_name:
            environment.update(
                {
                    "GIT_AUTHOR_NAME": self.settings.git_user_name,
                    "GIT_COMMITTER_NAME": self.settings.git_user_name,
                }
            )
        if self.settings.git_user_email:
            environment.update(
                {
                    "GIT_AUTHOR_EMAIL": self.settings.git_user_email,
                    "GIT_COMMITTER_EMAIL": self.settings.git_user_email,
                }
            )
        return GitService(environment=environment)

    def _build_ui(self) -> None:
        toolbar = QToolBar(tr("主要操作"))
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        add_action = QAction(tr("＋ 添加项目"), self)
        add_action.triggered.connect(self.add_project)
        toolbar.addAction(add_action)
        edit_action = QAction(tr("编辑项目"), self)
        edit_action.triggered.connect(self.edit_project)
        toolbar.addAction(edit_action)
        remove_action = QAction(tr("移出列表"), self)
        remove_action.triggered.connect(self.remove_project)
        toolbar.addAction(remove_action)
        toolbar.addSeparator()
        clone_all_action = QAction(tr("下载全部"), self)
        clone_all_action.triggered.connect(self.clone_all)
        toolbar.addAction(clone_all_action)
        update_all_action = QAction(tr("一键更新全部"), self)
        update_all_action.triggered.connect(self.update_all)
        toolbar.addAction(update_all_action)
        toolbar.addSeparator()
        settings_action = QAction(tr("工作区与 SSH 设置"), self)
        settings_action.triggered.connect(self.open_settings)
        toolbar.addAction(settings_action)
        self._toolbar_actions = [
            add_action,
            edit_action,
            remove_action,
            clone_all_action,
            update_all_action,
            settings_action,
        ]

        self.project_tree = QTreeWidget()
        self.project_tree.setHeaderLabels(
            [tr("项目"), tr("状态"), tr("当前版本"), tr("同步"), tr("本地文件夹")]
        )
        self.project_tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.project_tree.setRootIsDecorated(False)
        self.project_tree.setAlternatingRowColors(True)
        self.project_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.project_tree.itemSelectionChanged.connect(self._project_selected)
        header = self.project_tree.header()
        header.resizeSection(0, 120)
        header.resizeSection(1, 105)
        header.resizeSection(2, 115)
        header.resizeSection(3, 60)
        header.setStretchLastSection(True)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        workspace_label = QLabel()
        workspace_label.setObjectName("workspaceLabel")
        workspace_label.setStyleSheet("color: #657087; padding: 3px;")
        self.workspace_label = workspace_label
        left_layout.addWidget(workspace_label)
        left_layout.addWidget(self.project_tree, 1)
        refresh_button = QPushButton(tr("刷新项目状态"))
        refresh_button.clicked.connect(self.refresh_statuses)
        left_layout.addWidget(refresh_button)

        self.detail_title = QLabel(tr("选择一个项目"))
        self.detail_title.setStyleSheet("font-size: 22px; font-weight: 700;")
        self.detail_subtitle = QLabel(tr("从左侧列表选择项目后即可操作。"))
        self.detail_subtitle.setWordWrap(True)
        self.detail_subtitle.setStyleSheet("color: #657087;")

        self.project_status_summary = QFrame()
        self.project_status_summary.setObjectName("projectStatusSummary")
        self.project_status_summary.setStyleSheet(
            "QFrame#projectStatusSummary {"
            "background: #eef4ff; border: 1px solid #cfdbf5; border-radius: 9px;"
            "}"
        )
        summary_layout = QHBoxLayout(self.project_status_summary)
        summary_layout.setContentsMargins(12, 8, 12, 8)
        summary_layout.setSpacing(18)

        def add_summary_field(caption: str, object_name: str, stretch: int = 1) -> QLabel:
            field = QWidget()
            field_layout = QVBoxLayout(field)
            field_layout.setContentsMargins(0, 0, 0, 0)
            field_layout.setSpacing(2)
            caption_label = QLabel(caption)
            caption_label.setStyleSheet("color: #657087; font-size: 11px;")
            value_label = QLabel("—")
            value_label.setObjectName(object_name)
            value_label.setStyleSheet("font-weight: 700;")
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            field_layout.addWidget(caption_label)
            field_layout.addWidget(value_label)
            summary_layout.addWidget(field, stretch)
            return value_label

        self.project_state_value = add_summary_field(tr("状态"), "projectStateValue")
        self.project_branch_value = add_summary_field(tr("当前版本"), "projectBranchValue")
        self.project_sync_value = add_summary_field(tr("同步"), "projectSyncValue")
        self.project_path_value = add_summary_field(tr("本地文件夹"), "projectPathValue", 2)

        self.version_control_workflow = QGroupBox(tr("常用操作"))
        self.version_control_workflow.setObjectName("versionControlWorkflow")
        self.version_control_workflow.setMinimumHeight(195)
        self.version_control_workflow.setStyleSheet(
            "QGroupBox#versionControlWorkflow { background: #ffffff; "
            "border: 1px solid #dfe4ea; border-radius: 10px; margin-top: 9px; "
            "padding: 3px; } "
            "QGroupBox#versionControlWorkflow::title { subcontrol-origin: margin; "
            "left: 10px; padding: 0 4px; }"
        )
        workflow_layout = QVBoxLayout(self.version_control_workflow)
        workflow_layout.setContentsMargins(6, 10, 6, 6)
        workflow_layout.setSpacing(4)
        workflow_card_style = (
            "QFrame { background: #f8fafc; border: 1px solid #e0e6ef; "
            "border-radius: 7px; } QLabel { border: 0; background: transparent; }"
        )

        self.workflow_step_1 = QFrame()
        self.workflow_step_1.setObjectName("workflowStep1")
        self.workflow_step_1.setStyleSheet(workflow_card_style)
        step_1_layout = QHBoxLayout(self.workflow_step_1)
        step_1_layout.setContentsMargins(10, 3, 10, 3)
        self.workflow_step_1_title = QLabel(f"1  {tr('下载到本机（Clone）')}")
        self.workflow_step_1_title.setObjectName("workflowStep1Title")
        self.workflow_step_1_title.setMinimumWidth(185)
        self.workflow_step_1_title.setStyleSheet("font-weight: 700; color: #2859cc;")
        self.clone_button = QPushButton(tr("下载到本机（Clone）"))
        self.clone_button.setProperty("primary", True)
        self.clone_button.clicked.connect(self.clone_selected)
        self.open_folder_button = QPushButton(tr("打开项目文件夹"))
        self.open_folder_button.clicked.connect(self.open_selected_folder)
        step_1_layout.addWidget(self.workflow_step_1_title)
        step_1_layout.addWidget(self.clone_button)
        step_1_layout.addWidget(self.open_folder_button)
        step_1_layout.addStretch(1)

        self.workflow_step_2 = QFrame()
        self.workflow_step_2.setObjectName("workflowStep2")
        self.workflow_step_2.setStyleSheet(workflow_card_style)
        self.workflow_step_2.setMinimumHeight(74)
        step_2_layout = QGridLayout(self.workflow_step_2)
        step_2_layout.setContentsMargins(10, 3, 10, 3)
        step_2_layout.setHorizontalSpacing(8)
        step_2_layout.setVerticalSpacing(5)
        self.workflow_step_2_title = QLabel(f"2  {tr('开始新工作')}")
        self.workflow_step_2_title.setObjectName("workflowStep2Title")
        self.workflow_step_2_title.setMinimumWidth(185)
        self.workflow_step_2_title.setStyleSheet("font-weight: 700; color: #2859cc;")
        self.ref_combo = QComboBox()
        self.ref_combo.setMinimumWidth(210)
        self.ref_combo.setPlaceholderText(tr("选择 Branch 或 Tag"))
        self.switch_button = QPushButton(tr("切换版本"))
        self.switch_button.clicked.connect(self.switch_ref)
        self.update_button = QPushButton(tr("更新到最新 devel（Fetch + Rebase）"))
        self.update_button.clicked.connect(self.update_selected)
        self.feature_button = QPushButton(tr("开始新工作（Feature Branch）"))
        self.feature_button.clicked.connect(self.create_feature_branch)
        step_2_layout.addWidget(self.workflow_step_2_title, 0, 0, 2, 1)
        step_2_layout.addWidget(self.ref_combo, 0, 1)
        step_2_layout.addWidget(self.switch_button, 0, 2)
        step_2_layout.addWidget(self.update_button, 1, 1)
        step_2_layout.addWidget(self.feature_button, 1, 2)
        step_2_layout.setColumnStretch(1, 1)

        self.workflow_step_3 = QFrame()
        self.workflow_step_3.setObjectName("workflowStep3")
        self.workflow_step_3.setStyleSheet(workflow_card_style)
        step_3_layout = QHBoxLayout(self.workflow_step_3)
        step_3_layout.setContentsMargins(10, 3, 10, 3)
        self.workflow_step_3_title = QLabel(f"3  {tr('Commit & Push')}")
        self.workflow_step_3_title.setObjectName("workflowStep3Title")
        self.workflow_step_3_title.setMinimumWidth(185)
        self.workflow_step_3_title.setStyleSheet("font-weight: 700; color: #2859cc;")
        # Qt treats a single ampersand as a keyboard-mnemonic marker.  Doubling
        # it keeps the user-facing label as the literal “Commit & Push”.
        self.commit_push_button = QPushButton(tr("Commit && Push"))
        self.commit_push_button.setAccessibleName(tr("Commit & Push"))
        self.commit_push_button.setProperty("primary", True)
        self.commit_push_button.setToolTip(
            tr("提交全部已审阅的改动，并上传当前 Feature；没有改动时会重试上传现有 Commit。")
        )
        self.commit_push_button.clicked.connect(self.commit_and_push)
        step_3_layout.addWidget(self.workflow_step_3_title)
        step_3_layout.addWidget(self.commit_push_button)
        step_3_layout.addStretch(1)

        self.workflow_steps = (
            self.workflow_step_1,
            self.workflow_step_2,
            self.workflow_step_3,
        )
        self.workflow_step_titles = (
            self.workflow_step_1_title,
            self.workflow_step_2_title,
            self.workflow_step_3_title,
        )
        for step in self.workflow_steps:
            workflow_layout.addWidget(step)

        safety = QLabel(
            tr(
                "安全规则：切换版本和 Rebase 遇到未提交改动时会停止；"
                "Commit & Push 会先列出磁盘上的全部改动供审阅。"
                "Rebase 冲突会自动恢复；如上传需要 Force Push，会先说明风险并等待确认。"
                "工具不会丢弃未提交改动。"
            )
        )
        safety.setObjectName("versionControlSafetyNotice")
        safety.setWordWrap(True)
        safety.setStyleSheet(
            "background: #fff8e8; color: #725313; padding: 10px; border-radius: 7px;"
        )

        self.history_widget = HistoryWidget()
        self.history_widget.refresh_requested.connect(self.refresh_selected_history)
        self.history_group = QGroupBox(tr("History"))
        self.history_group.setObjectName("versionHistory")
        self.history_group.setMinimumHeight(170)
        history_layout = QVBoxLayout(self.history_group)
        history_layout.setContentsMargins(4, 6, 4, 4)
        history_layout.addWidget(self.history_widget)

        right = QWidget()
        right.setObjectName("versionControlWorkspace")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        right_layout.addWidget(self.detail_title)
        right_layout.addWidget(self.detail_subtitle)
        right_layout.addWidget(self.project_status_summary)
        right_layout.addWidget(self.version_control_workflow)
        right_layout.addWidget(self.history_group, 1)
        right_layout.addWidget(safety)
        self.version_control_workspace = right

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([520, 720])
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.addWidget(splitter)
        self.setCentralWidget(central)

        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(1000)
        self.log_dock = QDockWidget(tr("操作记录与诊断"), self)
        self.log_dock.setObjectName("diagnosticDock")
        self.log_dock.setWidget(self.log_output)
        self.log_dock.setMinimumHeight(140)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.log_dock)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(160)
        self.progress.hide()
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.statusBar().showMessage(tr("就绪"))
        self.statusBar().addPermanentWidget(self.progress)
        self._update_workspace_label()
        self._set_project_actions_enabled(False)

    def _set_initial_dock_sizes(self) -> None:
        """Keep the diagnostic log compact so History has useful first-run space."""

        self.resizeDocks([self.log_dock], [140], Qt.Vertical)

    def _configure_auto_update(self) -> None:
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(lambda: self.update_all(automatic=True))
        self._restart_auto_timer()

    def _restart_auto_timer(self) -> None:
        self.auto_timer.stop()
        if self.settings.auto_update_enabled:
            self.auto_timer.start(self.settings.auto_update_minutes * 60 * 1000)

    def _update_workspace_label(self) -> None:
        workspace = self.settings.workspace or tr("尚未设置工作区")
        self.workspace_label.setText(tr("工作区：{workspace}", workspace=workspace))

    def _persist_settings(self, candidate: AppSettings) -> bool:
        try:
            self.store.save(candidate)
        except OSError as exc:
            QMessageBox.critical(self, tr("无法保存配置"), str(exc))
            return False
        self.settings = candidate
        return True

    def _require_ssh_identity(self) -> None:
        if not self.settings.ssh_key_path:
            raise RuntimeError(tr("尚未配置 SSH 密钥，请打开“工作区与 SSH 设置”"))
        result = SshService.validate_private_key(Path(self.settings.ssh_key_path).expanduser())
        if not result.ok:
            raise RuntimeError(
                tr(
                    "SSH 身份不可用：{message}。为安全起见不会回退到其他密钥",
                    message=result.message,
                )
            )

    def _verify_project_remote(self, project: ProjectConfig, path: Path) -> None:
        self._require_ssh_identity()
        self._git.verify_remote_matches(path, project.ssh_url)

    def _workspace(self) -> Optional[Path]:
        if not self.settings.workspace:
            QMessageBox.information(self, tr("请先设置工作区"), tr("请选择工作区并完成 SSH 设置。"))
            self.open_settings()
            return None
        path = Path(self.settings.workspace).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
            return path.resolve()
        except OSError as exc:
            QMessageBox.critical(self, tr("工作区不可用"), str(exc))
            return None

    def _selected_project(self) -> Optional[ProjectConfig]:
        items = self.project_tree.selectedItems()
        if not items:
            return None
        return self.settings.project_by_id(str(items[0].data(0, PROJECT_ID_ROLE)))

    def _project_path(self, project: ProjectConfig) -> Optional[Path]:
        workspace = self._workspace()
        if workspace is None:
            return None
        try:
            return project.local_path(workspace)
        except ValueError as exc:
            QMessageBox.warning(self, tr("项目路径无效"), str(exc))
            return None

    @staticmethod
    def _is_repository(path: Path) -> bool:
        return path.is_dir() and (path / ".git").exists()

    def _rebuild_project_tree(self, select_id: str = "") -> None:
        current_id = select_id
        selected = self._selected_project()
        if not current_id and selected:
            current_id = selected.project_id
        self.project_tree.clear()
        workspace = Path(self.settings.workspace).expanduser() if self.settings.workspace else None
        for project in self.settings.projects:
            path = project.local_path(workspace) if workspace else Path(project.folder)
            status = self._status_cache.get(project.project_id)
            columns = self._status_columns(project, path, status)
            item = QTreeWidgetItem(columns)
            item.setData(0, PROJECT_ID_ROLE, project.project_id)
            if not project.enabled:
                for index in range(5):
                    item.setForeground(index, QColor("#8993a4"))
                item.setToolTip(0, tr("此项目不参与批量操作和自动更新"))
            self.project_tree.addTopLevelItem(item)
            if project.project_id == current_id:
                self.project_tree.setCurrentItem(item)
        self._update_workspace_label()
        if not self.settings.projects:
            self.detail_title.setText(tr("还没有项目"))
            self.detail_subtitle.setText(tr("点击工具栏中的“添加项目”，粘贴 GitHub 仓库地址。"))
            self.ref_combo.clear()
            self.history_widget.show_no_selection()
            self._update_project_summary(None, None)
            self._set_project_actions_enabled(False)

    def _status_columns(
        self, project: ProjectConfig, path: Path, status: Optional[object]
    ) -> List[str]:
        if not self._is_repository(path):
            return [project.name, tr("未下载"), "—", "—", project.folder]
        if status is None:
            return [project.name, tr("等待刷新"), "…", "…", project.folder]
        branch = _value(status, "current_branch", "branch", default="") or "Tag / Detached"
        dirty = bool(_value(status, "is_dirty", "dirty", default=False))
        rebase = bool(_value(status, "rebase_in_progress", "is_rebasing", default=False))
        ahead = int(_value(status, "ahead", "ahead_count", default=0) or 0)
        behind = int(_value(status, "behind", "behind_count", default=0) or 0)
        upstream = _value(status, "upstream", default=None)
        if rebase:
            state = tr("更新冲突")
        elif dirty:
            state = tr("有本地改动")
        else:
            state = tr("正常")
        if not upstream and not _value(status, "branch", default=None):
            sync = tr("只读版本")
        elif not upstream:
            sync = tr("未关联远程")
        elif ahead or behind:
            sync = f"↑{ahead} ↓{behind}"
        else:
            sync = tr("已是最新")
        return [project.name, state, str(branch), sync, project.folder]

    def _update_project_summary(
        self, project: Optional[ProjectConfig], path: Optional[Path]
    ) -> None:
        """Render the selected repository's important Git state at a glance."""

        if project is None or path is None:
            state, branch, sync, local_path = "—", "—", "—", "—"
        else:
            status = self._status_cache.get(project.project_id)
            columns = self._status_columns(project, path, status)
            state, branch, sync = columns[1], columns[2], columns[3]
            local_path = str(path)

        self.project_state_value.setText(state)
        self.project_branch_value.setText(branch)
        self.project_sync_value.setText(sync)
        display_path = Path(local_path).name if local_path != "—" else local_path
        self.project_path_value.setText(display_path)
        self.project_path_value.setToolTip("" if local_path == "—" else local_path)

        if state == tr("更新冲突"):
            color = "#b42318"
        elif state == tr("有本地改动"):
            color = "#9a6700"
        elif state == tr("正常"):
            color = "#177245"
        else:
            color = "#44506a"
        self.project_state_value.setStyleSheet(f"font-weight: 700; color: {color};")

    def _project_selected(self) -> None:
        project = self._selected_project()
        if project is None:
            self.detail_title.setText(tr("选择一个项目"))
            self.detail_subtitle.setText(tr("从左侧列表选择项目后即可操作。"))
            self.ref_combo.clear()
            self.history_widget.show_no_selection()
            self._update_project_summary(None, None)
            self._set_project_actions_enabled(False)
            return
        path = self._project_path(project)
        if path is None:
            self.history_widget.show_no_selection()
            self._update_project_summary(project, None)
            self._set_project_actions_enabled(False)
            return
        cloned = self._is_repository(path)
        self.detail_title.setText(project.name)
        self.detail_subtitle.setText(project.ssh_url)
        self._update_project_summary(project, path)
        self.clone_button.setEnabled(not cloned and self._active_jobs == 0)
        self.open_folder_button.setEnabled(path.exists() and self._active_jobs == 0)
        for button in (
            self.update_button,
            self.switch_button,
            self.feature_button,
            self.commit_push_button,
        ):
            button.setEnabled(cloned and self._active_jobs == 0)
        self.ref_combo.setEnabled(cloned and self._active_jobs == 0)
        if cloned and self._refs_loaded_for != project.project_id:
            self._load_refs(project, path)
        elif not cloned:
            self.ref_combo.clear()
            self.history_widget.show_not_cloned()
        elif self._history_loaded_for != project.project_id:
            self._load_history(project, path)

    def _set_project_actions_enabled(self, enabled: bool) -> None:
        for widget in (
            self.clone_button,
            self.open_folder_button,
            self.update_button,
            self.ref_combo,
            self.switch_button,
            self.feature_button,
            self.commit_push_button,
        ):
            widget.setEnabled(enabled)

    def open_settings(self) -> None:
        if self._active_jobs:
            return
        self.auto_timer.stop()
        dialog = SettingsDialog(self.settings, self)
        result = dialog.exec()
        if result != SettingsDialog.Accepted:
            self._restart_auto_timer()
            return
        candidate = copy.deepcopy(self.settings)
        dialog.apply_to(candidate)
        language_changed = candidate.language != self.settings.language
        if not self._persist_settings(candidate):
            self._restart_auto_timer()
            return
        self._git = self._new_git_service()
        self._restart_auto_timer()
        self._status_cache.clear()
        self._refs_loaded_for = ""
        self._history_loaded_for = ""
        self._rebuild_project_tree()
        if language_changed:
            QMessageBox.information(
                self,
                tr("语言设置已保存"),
                tr("重新启动应用后，界面将切换为所选语言。"),
            )
        self.refresh_statuses()

    def add_project(self) -> None:
        if self._active_jobs:
            return
        self.auto_timer.stop()
        dialog = ProjectDialog(parent=self)
        result = dialog.exec()
        self._restart_auto_timer()
        if result != ProjectDialog.Accepted:
            return
        project = dialog.project()
        if not project.project_id:
            project.project_id = os.urandom(16).hex()
        if not self._project_is_unique(project):
            return
        candidate = copy.deepcopy(self.settings)
        candidate.projects.append(project)
        if self._persist_settings(candidate):
            self._rebuild_project_tree(project.project_id)

    def edit_project(self) -> None:
        if self._active_jobs:
            return
        original = self._selected_project()
        if original is None:
            QMessageBox.information(self, tr("请选择项目"), tr("请先从列表中选择要编辑的项目。"))
            return
        locked = False
        if self.settings.workspace:
            try:
                locked = self._is_repository(
                    original.local_path(Path(self.settings.workspace).expanduser())
                )
            except ValueError:
                locked = False
        self.auto_timer.stop()
        dialog = ProjectDialog(original, self, repository_locked=locked)
        result = dialog.exec()
        self._restart_auto_timer()
        if result != ProjectDialog.Accepted:
            return
        updated = dialog.project()
        if locked and (
            updated.ssh_url.casefold() != original.ssh_url.casefold()
            or updated.folder.casefold() != original.folder.casefold()
        ):
            QMessageBox.critical(
                self,
                tr("已下载项目不能更换仓库"),
                tr("为避免把文件上传到错误仓库，已下载项目不能修改 GitHub 地址或本地文件夹。"),
            )
            return
        if not self._project_is_unique(updated, ignore_id=original.project_id):
            return
        candidate = copy.deepcopy(self.settings)
        index = next(
            index
            for index, item in enumerate(candidate.projects)
            if item.project_id == original.project_id
        )
        candidate.projects[index] = updated
        if self._persist_settings(candidate):
            self._status_cache.pop(original.project_id, None)
            self._refs_loaded_for = ""
            self._history_loaded_for = ""
            self._rebuild_project_tree(updated.project_id)

    def _project_is_unique(self, project: ProjectConfig, ignore_id: str = "") -> bool:
        for existing in self.settings.projects:
            if existing.project_id == ignore_id:
                continue
            if existing.folder.casefold() == project.folder.casefold():
                QMessageBox.warning(
                    self, tr("本地文件夹重复"), tr("每个项目必须使用不同的本地文件夹。")
                )
                return False
            if existing.ssh_url.casefold() == project.ssh_url.casefold():
                QMessageBox.warning(self, tr("项目重复"), tr("该 GitHub 项目已经在列表中。"))
                return False
        return True

    def remove_project(self) -> None:
        if self._active_jobs:
            return
        project = self._selected_project()
        if project is None:
            return
        if not ask_yes_no(
            self,
            tr("从列表移出项目"),
            tr(
                "要把“{project}”从项目列表移出吗？\n\n本地项目文件不会被删除。",
                project=project.name,
            ),
        ):
            return
        candidate = copy.deepcopy(self.settings)
        candidate.projects = [
            item for item in candidate.projects if item.project_id != project.project_id
        ]
        if self._persist_settings(candidate):
            self._status_cache.pop(project.project_id, None)
            self._refs_loaded_for = ""
            self._history_loaded_for = ""
            self._rebuild_project_tree()

    def _run_worker(
        self,
        label: str,
        function: Callable[[], object],
        success: Callable[[object], None],
        *,
        failure: Optional[Callable[[object], None]] = None,
        after_finished: Optional[Callable[[], None]] = None,
    ) -> None:
        self._active_jobs += 1
        self.progress.setRange(0, 0)
        self.progress.show()
        self.statusBar().showMessage(label)
        self._set_project_actions_enabled(False)
        for action in self._toolbar_actions:
            action.setEnabled(False)
        worker = Worker(function)
        self._workers.add(worker)
        worker.signals.succeeded.connect(success)
        worker.signals.failed.connect(failure or self._worker_failed)

        def finished() -> None:
            self._active_jobs = max(0, self._active_jobs - 1)
            self._workers.discard(worker)
            if self._active_jobs == 0:
                self.progress.hide()
                self.statusBar().showMessage(tr("就绪"), 3000)
                for action in self._toolbar_actions:
                    action.setEnabled(True)
                if after_finished is not None:
                    after_finished()
                self._project_selected()

        worker.signals.finished.connect(finished)
        self._thread_pool.start(worker)

    def _worker_failed(self, error: object) -> None:
        if isinstance(error, BaseException):
            detail = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        else:
            detail = str(error)
        LOGGER.error("Background operation failed:\n%s", detail)
        self._append_log(tr("操作失败"), detail)
        QMessageBox.critical(self, tr("操作失败"), self._friendly_error(error))

    @staticmethod
    def _friendly_error(error: object) -> str:
        if isinstance(error, RemoteMismatchError):
            expected = error.details.get("expected", tr("配置中的仓库"))
            actual = error.details.get("actual", tr("本地 origin"))
            return tr(
                "为防止上传到错误仓库，操作已停止。\n\n配置：{expected}\n本地：{actual}",
                expected=expected,
                actual=actual,
            )
        if isinstance(error, WorkingTreeChangedError):
            return tr("文件列表在审阅后发生了变化。没有提交任何文件，请重新点击并检查最新列表。")
        if isinstance(error, DirtyWorkingTreeError):
            return tr("项目有尚未提交的磁盘改动。请先使用 Commit & Push，或请同事协助处理。")
        if isinstance(error, GitServiceError):
            command_output = ""
            if error.result is not None:
                command_output = "\n".join(
                    (error.result.stderr, error.result.stdout)
                ).casefold()
            if "permission denied (publickey)" in command_output:
                return tr(
                    "GitHub SSH 身份验证失败。请在“工作区与 SSH 设置”重新测试连接，"
                    "并确认所选公钥已添加到有权访问此仓库的 GitHub 账号。"
                )
            if "repository not found" in command_output:
                return tr(
                    "GitHub 找不到该仓库，或当前账号没有访问权限。"
                    "请检查项目 GitHub 地址、测试连接显示的账号，"
                    "以及组织仓库的 SSO 授权。"
                )
            messages = {
                "git_executable_not_found": tr(
                    "电脑上没有找到 Git。请安装 Git 后完全退出并重新打开应用。"
                ),
                "repository_not_found": tr("本地文件夹不是可用的 Git 项目。请确认项目已完整下载。"),
                "destination_not_empty": tr(
                    "目标文件夹不是空文件夹。为避免覆盖文件，下载已停止；请改用新的本地文件夹名。"
                ),
                "detached_head": tr(
                    "当前打开的是只读 Tag。请先切换到 Branch，或从当前版本开始新 Feature。"
                ),
                "no_upstream": tr("找不到 origin/devel。请确认 GitHub 上存在 devel 分支并重试。"),
                "rebase_conflict": tr(
                    "更新遇到文件冲突，操作已停止，项目已自动安全恢复到更新前的状态。请让熟悉 Git 的同事处理冲突后再试。"
                ),
                "rebase_recovery_failed": tr(
                    "更新遇到冲突，且自动恢复未能完整完成。请不要继续操作该项目，并让熟悉 Git 的同事协助检查。"
                ),
                "rebase_in_progress": tr(
                    "项目中存在旧的未完成 Rebase。为避免损坏文件，操作已停止；请让熟悉 Git 的同事协助恢复。"
                ),
                "repository_operation_in_progress": tr(
                    "项目有未完成的合并、拣选或文件冲突。为防止提交冲突标记，操作已停止；请让熟悉 Git 的同事先完成或中止该操作。"
                ),
                "ref_not_found": tr("所选 Branch 或 Tag 已不存在。请刷新项目状态后重新选择。"),
                "branch_already_exists": tr("同名 Feature Branch 已经存在，请换一个工作名称。"),
                "invalid_feature_branch": tr(
                    "Feature 名称不能被 Git 使用，请仅使用简短的字母、数字、横线或下划线。"
                ),
                "not_feature_branch": tr("当前不是 feature/* 分支。请先点击“开始新工作”。"),
                "remote_feature_diverged": tr(
                    "远端 Feature 在上次 Fetch 后发生了变化。为避免覆盖同事的新提交，上传已拒绝；请先与团队确认并重新更新。"
                ),
                "force_push_required": tr(
                    "这个 Feature 的 Commit 历史已被 Rebase 改写，需要确认 Force Push 后才能上传。"
                ),
                "no_changes_to_commit": tr("当前没有可建立 Git 版本的文件改动。"),
                "invalid_remote": tr("本地项目缺少 origin 远程仓库。为避免误传，操作已停止。"),
                "invalid_github_ssh_url": tr(
                    "请输入 GitHub SSH 地址，例如 git@github.com:owner/repository.git"
                ),
                "git_command_timeout": tr("Git 操作超时。请检查网络后重试。"),
                "git_command_failed": tr(
                    "Git 操作未完成。请查看底部“操作记录与诊断”，或请熟悉 Git 的同事协助。"
                ),
            }
            return messages.get(error.error_code, error.message)
        return str(error) or tr("未知错误")

    def _append_log(self, title: str, detail: object) -> None:
        self.log_output.appendPlainText(f"[{title}]\n{detail}\n")

    def refresh_statuses(self) -> None:
        if self._active_jobs:
            return
        workspace = self._workspace()
        if workspace is None:
            return
        self._refs_loaded_for = ""
        self._history_loaded_for = ""
        projects = [
            project
            for project in self.settings.projects
            if self._is_repository(project.local_path(workspace))
        ]
        if not projects:
            self._rebuild_project_tree()
            return

        def work() -> List[Tuple[str, object]]:
            results: List[Tuple[str, object]] = []
            for project in projects:
                try:
                    results.append(
                        (project.project_id, self._git.status(project.local_path(workspace)))
                    )
                except Exception as exc:
                    results.append((project.project_id, exc))
            return results

        def done(raw: object) -> None:
            for project_id, result in raw:  # type: ignore[union-attr]
                if not isinstance(result, Exception):
                    self._status_cache[project_id] = result
                else:
                    self._status_cache.pop(project_id, None)
                    self._append_log(tr("刷新状态失败"), result)
            selected = self._selected_project()
            self._rebuild_project_tree(selected.project_id if selected else "")

        self._run_worker(tr("正在刷新项目状态…"), work, done)

    def _load_refs(self, project: ProjectConfig, path: Path) -> None:
        if self._active_jobs:
            return

        needs_status_refresh = False

        def work() -> Tuple[Sequence[object], Sequence[object]]:
            return self._git.list_branches(path, include_remote=True), self._git.list_tags(path)

        def done(raw: object) -> None:
            nonlocal needs_status_refresh
            if self._selected_project() != project:
                return
            branches, tags = raw  # type: ignore[misc]
            self.ref_combo.blockSignals(True)
            self.ref_combo.clear()
            for branch in branches:
                name = str(_value(branch, "name", "short_name", default=branch))
                is_remote = bool(_value(branch, "is_remote", "remote", default=False))
                label = f"Branch · {name}"
                self.ref_combo.addItem(label, ("branch", name, is_remote))
                if bool(_value(branch, "is_current", "current", default=False)):
                    self.ref_combo.setCurrentIndex(self.ref_combo.count() - 1)
            for tag in tags:
                name = str(_value(tag, "name", default=tag))
                self.ref_combo.addItem(tr("Tag · {name}（只读）", name=name), ("tag", name, False))
            self.ref_combo.blockSignals(False)
            self._refs_loaded_for = project.project_id
            needs_status_refresh = project.project_id not in self._status_cache

        def failed(error: object) -> None:
            self._refs_loaded_for = project.project_id
            self.ref_combo.clear()
            self._worker_failed(error)

        def after_finished() -> None:
            if needs_status_refresh and project.project_id not in self._status_cache:
                self.refresh_statuses()

        self._run_worker(
            tr("正在读取 {project} 的版本…", project=project.name),
            work,
            done,
            failure=failed,
            after_finished=after_finished,
        )

    def refresh_selected_history(self) -> None:
        project = self._selected_project()
        path = self._project_path(project) if project else None
        if not project or path is None or not self._is_repository(path) or self._active_jobs:
            return
        self._history_loaded_for = ""
        self._load_history(project, path)

    def _load_history(self, project: ProjectConfig, path: Path) -> None:
        if self._active_jobs:
            return
        self._history_loaded_for = project.project_id
        self.history_widget.show_loading(project.name)

        def done(raw: object) -> None:
            selected = self._selected_project()
            if selected is None or selected.project_id != project.project_id:
                return
            self.history_widget.show_entries(raw)  # type: ignore[arg-type]

        def failed(error: object) -> None:
            selected = self._selected_project()
            if selected is None or selected.project_id != project.project_id:
                return
            message = self._friendly_error(error)
            self.history_widget.show_error(message)
            self._append_log(tr("读取 History 失败"), error)

        self._run_worker(
            tr("正在读取 {project} 的 History…", project=project.name),
            lambda: self._git.list_history(path, limit=50),
            done,
            failure=failed,
        )

    def clone_selected(self) -> None:
        project = self._selected_project()
        if project:
            self._clone_projects([project])

    def clone_all(self) -> None:
        workspace = self._workspace()
        if workspace is None:
            return
        projects = [
            project
            for project in self.settings.projects
            if project.enabled and not self._is_repository(project.local_path(workspace))
        ]
        if not projects:
            QMessageBox.information(self, tr("无需下载"), tr("所有已启用项目都已经下载到工作区。"))
            return
        self._clone_projects(projects)

    def _clone_projects(self, projects: Sequence[ProjectConfig]) -> None:
        workspace = self._workspace()
        if workspace is None or self._active_jobs:
            return

        def operation(project: ProjectConfig) -> object:
            self._require_ssh_identity()
            url = normalize_github_ssh_url(project.ssh_url)
            return self._git.clone(url, project.local_path(workspace))

        self._run_batch(tr("正在下载项目…"), projects, operation)

    def update_selected(self) -> None:
        project = self._selected_project()
        if project:
            self._update_projects([project])

    def update_all(self, automatic: bool = False) -> None:
        if self._active_jobs or (automatic and QApplication.activeModalWidget() is not None):
            return
        workspace = self._workspace()
        if workspace is None:
            return
        projects = [
            project
            for project in self.settings.projects
            if project.enabled and self._is_repository(project.local_path(workspace))
        ]
        if not projects:
            if not automatic:
                QMessageBox.information(self, tr("没有可更新项目"), tr("请先下载项目。"))
            return
        self._update_projects(projects, notify=not automatic)

    def _update_projects(self, projects: Sequence[ProjectConfig], notify: bool = True) -> None:
        workspace = self._workspace()
        if workspace is None:
            return

        def update(project: ProjectConfig) -> object:
            path = project.local_path(workspace)
            self._verify_project_remote(project, path)
            return self._git.fetch_and_rebase(path, "devel")

        self._run_batch(
            tr("正在 Fetch 并 Rebase…"),
            projects,
            update,
            notify=notify,
        )

    def _confirm_force_push(self, error: ForcePushRequiredError) -> bool:
        branch = str(error.details.get("branch", "feature/*"))
        return ask_yes_no(
            self,
            tr("需要 Force Push 确认"),
            tr(
                "“{branch}”已经 Rebase 到最新 devel，Commit 历史因此发生了变化。\n\n"
                "继续上传需要使用带租约的 Force Push 更新远端 Feature。"
                "如果远端在 Fetch 后被其他人修改，上传会自动拒绝，不会覆盖对方的新提交。\n\n"
                "确认继续吗？",
                branch=branch,
            ),
        )

    def commit_and_push(self) -> None:
        project = self._selected_project()
        path = self._project_path(project) if project else None
        pending_action: Optional[Callable[[], None]] = None
        if not project or path is None or self._active_jobs:
            return

        def status_ready(raw: object) -> None:
            nonlocal pending_action
            branch = _value(raw, "branch", default="") or ""
            changes = tuple(_value(raw, "changes", default=()) or ())
            if not str(branch).startswith("feature/"):
                QMessageBox.warning(
                    self,
                    tr("请先开始 Feature 工作"),
                    tr("只有 feature/* 分支可以 Commit & Push。请先点击“开始新工作”。"),
                )
                return
            if not changes:

                def upload_existing_commit() -> None:
                    self._push_current_feature(project, path)

                pending_action = upload_existing_commit
                return
            if not self.settings.git_user_name or not self.settings.git_user_email:
                QMessageBox.information(
                    self,
                    tr("请先设置版本作者"),
                    tr("保存 Git 版本需要作者姓名和邮箱，请在设置中填写。"),
                )
                pending_action = self.open_settings
                return
            dialog = CommitDialog(project.name, path, changes, self)
            if dialog.exec() != CommitDialog.Accepted:
                return
            message = dialog.commit_message()

            def start_commit(allow_force_with_lease: bool = False) -> None:
                retry_force = False

                def committed(result: object) -> None:
                    self._append_log(
                        tr("Commit & Push 已完成：{project}", project=project.name), result
                    )
                    self._status_cache.pop(project.project_id, None)
                    self._history_loaded_for = ""
                    QMessageBox.information(
                        self,
                        tr("Commit & Push 完成"),
                        tr(
                            "“{project}”的当前 Feature 已提交并上传。",
                            project=project.name,
                        ),
                    )

                def commit_failed(error: object) -> None:
                    nonlocal retry_force
                    self._status_cache.pop(project.project_id, None)
                    if isinstance(error, ForcePushRequiredError):
                        retry_force = self._confirm_force_push(error)
                        if not retry_force:
                            self._append_log(tr("用户取消了 Force Push"), error)
                        return
                    if isinstance(error, PushFailedError):
                        self._append_log(tr("上传失败，本地 Commit 已保留"), error)
                        QMessageBox.warning(
                            self,
                            tr("本地 Commit 已保留，但上传失败"),
                            tr(
                                "本地 Commit {commit} 已安全保留。\n"
                                "修复网络、SSH 或权限后，再次点击 Commit & Push 即可重试上传。\n\n"
                                "{error}",
                                commit=error.commit_hash[:12],
                                error=error.message,
                            ),
                        )
                        return
                    if isinstance(error, CommitFailedError):
                        self._append_log(tr("Commit 失败，暂存状态已保留"), error)
                        QMessageBox.warning(
                            self,
                            tr("Commit 失败"),
                            tr(
                                "文件已保留在 Git 暂存区，没有丢失。请查看诊断信息后重试。\n\n"
                                "{error}",
                                error=error.message,
                            ),
                        )
                        return
                    self._worker_failed(error)

                def finished() -> None:
                    if retry_force:
                        QTimer.singleShot(0, lambda: start_commit(True))
                    else:
                        self.refresh_statuses()

                self._run_worker(
                    tr("正在 Commit & Push {project}…", project=project.name),
                    lambda: self._git.commit_and_push_feature(
                        path,
                        message,
                        expected_status=raw,
                        expected_remote_url=project.ssh_url,
                        allow_force_with_lease=allow_force_with_lease,
                    ),
                    committed,
                    failure=commit_failed,
                    after_finished=finished,
                )

            pending_action = start_commit

        def inspect() -> object:
            self._verify_project_remote(project, path)
            return self._git.status(path, include_commit_tree=True)

        def inspection_finished() -> None:
            if pending_action is not None:
                pending_action()

        self._run_worker(
            tr("正在检查 {project} 的文件更改…", project=project.name),
            inspect,
            status_ready,
            after_finished=inspection_finished,
        )

    def _push_current_feature(
        self,
        project: ProjectConfig,
        path: Path,
        allow_force_with_lease: bool = False,
    ) -> None:
        if self._active_jobs:
            return
        retry_force = False

        def uploaded(result: object) -> None:
            self._append_log(tr("Commit & Push 已完成：{project}", project=project.name), result)
            self._status_cache.pop(project.project_id, None)
            QMessageBox.information(
                self,
                tr("Commit & Push 完成"),
                tr("“{project}”的当前 Feature 已上传。", project=project.name),
            )

        def failed(error: object) -> None:
            nonlocal retry_force
            self._status_cache.pop(project.project_id, None)
            if isinstance(error, ForcePushRequiredError):
                retry_force = self._confirm_force_push(error)
                if not retry_force:
                    self._append_log(tr("用户取消了 Force Push"), error)
                return
            self._worker_failed(error)

        def finished() -> None:
            if retry_force:
                QTimer.singleShot(0, lambda: self._push_current_feature(project, path, True))
            else:
                self.refresh_statuses()

        self._run_worker(
            tr("正在 Commit & Push {project}…", project=project.name),
            lambda: self._git.push_current_feature(
                path,
                expected_remote_url=project.ssh_url,
                allow_force_with_lease=allow_force_with_lease,
            ),
            uploaded,
            failure=failed,
            after_finished=finished,
        )

    def _run_batch(
        self,
        label: str,
        projects: Sequence[ProjectConfig],
        operation: Callable[[ProjectConfig], object],
        *,
        notify: bool = True,
    ) -> None:
        if self._active_jobs:
            return

        def work() -> List[Tuple[str, str, bool, object]]:
            results: List[Tuple[str, str, bool, object]] = []
            for project in projects:
                try:
                    result = operation(project)
                    results.append((project.project_id, project.name, True, result))
                except Exception as exc:
                    results.append((project.project_id, project.name, False, exc))
            return results

        def done(raw: object) -> None:
            successes: List[str] = []
            failures: List[str] = []
            attention_failures: List[str] = []
            for project_id, name, ok, detail in raw:  # type: ignore[union-attr]
                self._append_log(f"{label} · {name}", detail)
                if ok:
                    successes.append(name)
                else:
                    friendly = self._friendly_error(detail)
                    failures.append(tr("{name}：{message}", name=name, message=friendly))
                    if getattr(detail, "error_code", "") in {
                        "rebase_conflict",
                        "rebase_in_progress",
                        "remote_mismatch",
                    }:
                        attention_failures.append(
                            tr("{name}：{message}", name=name, message=friendly)
                        )
            self._status_cache.clear()
            self._refs_loaded_for = ""
            self._history_loaded_for = ""
            self._rebuild_project_tree()
            if notify:
                summary = tr("成功：{count} 个项目", count=len(successes))
                if failures:
                    summary += (
                        "\n\n"
                        + tr("失败或安全跳过：\n")
                        + "\n".join(f"• {item}" for item in failures)
                    )
                    QMessageBox.warning(self, tr("批量操作已完成"), summary)
                else:
                    QMessageBox.information(self, tr("操作完成"), summary)
            elif attention_failures:
                QMessageBox.warning(
                    self,
                    tr("自动更新需要处理"),
                    tr(
                        "以下项目需要人工处理：\n\n{projects}",
                        projects="\n".join(f"• {item}" for item in attention_failures),
                    ),
                )

        self._run_worker(label, work, done, after_finished=self.refresh_statuses)

    def switch_ref(self) -> None:
        project = self._selected_project()
        path = self._project_path(project) if project else None
        data = self.ref_combo.currentData()
        if not project or path is None or not data:
            return
        kind, name, is_remote = data
        label = f"Branch {name}" if kind == "branch" else tr("Tag {name}（只读版本）", name=name)
        answer = ask_yes_no(self, tr("切换版本"), tr("确定切换到 {label} 吗？", label=label))
        if not answer:
            return

        def work() -> object:
            if kind == "tag":
                return self._git.switch_tag(path, name)
            return self._git.switch_branch(path, name)

        def done(result: object) -> None:
            self._append_log(tr("已切换 {project}", project=project.name), result)
            self._status_cache.pop(project.project_id, None)
            self._refs_loaded_for = ""
            self._history_loaded_for = ""

        self._run_worker(
            tr("正在切换 {project}…", project=project.name),
            work,
            done,
            after_finished=self.refresh_statuses,
        )

    def create_feature_branch(self) -> None:
        project = self._selected_project()
        path = self._project_path(project) if project else None
        if not project or path is None:
            return
        input_dialog = QInputDialog(self)
        input_dialog.setWindowTitle(tr("开始新工作"))
        input_dialog.setLabelText(
            tr("输入简短的工作名称（会自动添加 feature/）：\n例如：usb-c-power")
        )
        input_dialog.setOkButtonText(tr("确定"))
        input_dialog.setCancelButtonText(tr("取消"))
        if input_dialog.exec() != QInputDialog.Accepted:
            return
        name = input_dialog.textValue()
        if not name.strip():
            return

        def done(result: object) -> None:
            self._append_log(tr("已创建 {project} 功能分支", project=project.name), result)
            self._status_cache.pop(project.project_id, None)
            self._refs_loaded_for = ""
            self._history_loaded_for = ""

        self._run_worker(
            tr("正在创建 feature/{name}…", name=name.strip()),
            lambda: self._git.create_feature_branch(path, name.strip()),
            done,
            after_finished=self.refresh_statuses,
        )

    def open_selected_folder(self) -> None:
        project = self._selected_project()
        path = self._project_path(project) if project else None
        if path and path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._active_jobs:
            answer = ask_yes_no(
                self,
                tr("操作仍在进行"),
                tr("Git 操作仍在进行。立即退出可能使操作中断，是否仍要退出？"),
            )
            if not answer:
                event.ignore()
                return
        event.accept()
