from __future__ import annotations

import getpass
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from pcb_project_manager.i18n import language_options, normalize_language, tr
from pcb_project_manager.models import AppSettings
from pcb_project_manager.services.ssh_service import SshResult, SshService
from pcb_project_manager.ui.workers import Worker


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("工作区与 SSH 设置"))
        self.setMinimumWidth(680)
        self._thread_pool = QThreadPool.globalInstance()

        self.workspace_edit = QLineEdit(settings.workspace)
        workspace_button = QPushButton(tr("选择…"))
        workspace_button.clicked.connect(self._choose_workspace)
        workspace_row = QHBoxLayout()
        workspace_row.addWidget(self.workspace_edit, 1)
        workspace_row.addWidget(workspace_button)

        self.key_edit = QLineEdit(settings.ssh_key_path)
        key_button = QPushButton(tr("选择…"))
        key_button.clicked.connect(self._choose_key)
        generate_button = QPushButton(tr("生成新密钥"))
        generate_button.clicked.connect(self._generate_key)
        key_row = QHBoxLayout()
        key_row.addWidget(self.key_edit, 1)
        key_row.addWidget(key_button)
        key_row.addWidget(generate_button)

        self.git_name_edit = QLineEdit(
            settings.git_user_name or self._read_global_git_value("user.name")
        )
        self.git_name_edit.setPlaceholderText(tr("例如：Zhen Wang"))
        self.git_email_edit = QLineEdit(
            settings.git_user_email or self._read_global_git_value("user.email")
        )
        self.git_email_edit.setPlaceholderText(tr("例如：name@company.com"))

        self.language_combo = QComboBox()
        for code, label in language_options():
            self.language_combo.addItem(label, code)
        selected_language = normalize_language(settings.language)
        self.language_combo.setCurrentIndex(
            max(0, self.language_combo.findData(selected_language))
        )
        language_note = QLabel(tr("语言更改将在重新启动应用后生效。"))
        language_note.setStyleSheet("color: #657087;")

        self.auto_check = QCheckBox(tr("应用运行时自动更新已启用项目"))
        self.auto_check.setChecked(settings.auto_update_enabled)
        self.minutes_spin = QSpinBox()
        self.minutes_spin.setRange(5, 1440)
        self.minutes_spin.setSuffix(tr(" 分钟"))
        self.minutes_spin.setValue(settings.auto_update_minutes)

        self.ssh_status = QLabel(tr("选择或生成密钥后，请把公钥添加到 GitHub。"))
        self.ssh_status.setWordWrap(True)
        self.ssh_status.setStyleSheet("color: #657087;")
        copy_button = QPushButton(tr("复制公钥"))
        copy_button.clicked.connect(self._copy_public_key)
        github_button = QPushButton(tr("打开 GitHub SSH 设置"))
        github_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://github.com/settings/ssh/new"))
        )
        self.test_button = QPushButton(tr("测试 GitHub 连接"))
        self.test_button.clicked.connect(self._test_connection)
        ssh_actions = QHBoxLayout()
        ssh_actions.addWidget(copy_button)
        ssh_actions.addWidget(github_button)
        ssh_actions.addWidget(self.test_button)
        ssh_actions.addStretch(1)

        form = QFormLayout()
        form.addRow(tr("语言 / Language"), self.language_combo)
        form.addRow("", language_note)
        form.addRow(tr("工作区（Workplace）*"), workspace_row)
        form.addRow(tr("SSH 私钥 *"), key_row)
        form.addRow("", self.ssh_status)
        form.addRow("", ssh_actions)
        form.addRow(tr("版本作者姓名 *"), self.git_name_edit)
        form.addRow(tr("版本作者邮箱 *"), self.git_email_edit)
        form.addRow(tr("自动更新"), self.auto_check)
        form.addRow(tr("更新间隔"), self.minutes_spin)

        note = QLabel(
            tr(
                "自动更新会将 Feature Fetch 后 Rebase 到最新 origin/devel。"
                "存在未提交改动的项目会安全跳过，冲突会自动恢复；自动更新不会上传或 Force Push。"
                "Rebase 会更新受版本控制的工程文件，请先保存文件并关闭可能持续写入该项目的软件。"
            )
        )
        note.setWordWrap(True)
        note.setStyleSheet(
            "background: #eef4ff; color: #31558f; padding: 10px; border-radius: 6px;"
        )

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Save).setText(tr("保存设置"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("取消"))
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)

    @staticmethod
    def _read_global_git_value(key: str) -> str:
        executable = shutil.which("git")
        if not executable:
            return ""
        completed = subprocess.run(
            [executable, "config", "--global", "--get", key],
            capture_output=True,
            text=True,
            check=False,
        )
        return completed.stdout.strip() if completed.returncode == 0 else ""

    def _choose_workspace(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, tr("选择 PCB 项目工作区"), self.workspace_edit.text() or str(Path.home())
        )
        if directory:
            self.workspace_edit.setText(directory)

    def _choose_key(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            tr("选择 SSH 私钥"),
            self.key_edit.text() or str(Path.home() / ".ssh"),
            "SSH keys (*)",
        )
        if filename:
            self.key_edit.setText(filename)

    def _generate_key(self) -> None:
        suggested = self.key_edit.text() or str(SshService.suggested_key_path())
        filename, _ = QFileDialog.getSaveFileName(self, tr("保存新的 SSH 私钥"), suggested)
        if not filename:
            return
        result = SshService.generate_key(Path(filename), f"pcb-project-manager@{getpass.getuser()}")
        self._show_ssh_result(result)
        if result.ok:
            self.key_edit.setText(filename)
            self._copy_public_key()

    def _copy_public_key(self) -> None:
        try:
            public_key = SshService.read_public_key(Path(self.key_edit.text()).expanduser())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("无法复制公钥"), str(exc))
            return
        QApplication.clipboard().setText(public_key)
        self.ssh_status.setText(tr("公钥已复制。请粘贴到 GitHub 的 SSH key 页面。"))

    def _test_connection(self) -> None:
        private_key = Path(self.key_edit.text()).expanduser()
        self.test_button.setEnabled(False)
        self.ssh_status.setText(tr("正在连接 GitHub…"))
        worker = Worker(lambda: SshService.test_github(private_key))
        worker.signals.succeeded.connect(self._show_ssh_result)
        worker.signals.failed.connect(
            lambda error: self.ssh_status.setText(str(error).strip().splitlines()[-1])
        )
        worker.signals.finished.connect(lambda: self.test_button.setEnabled(True))
        self._thread_pool.start(worker)

    def _show_ssh_result(self, result: SshResult) -> None:
        color = "#18794e" if result.ok else "#b42318"
        self.ssh_status.setStyleSheet(f"color: {color};")
        self.ssh_status.setText(result.message + (f"\n{result.output}" if result.output else ""))

    def _validate_and_accept(self) -> None:
        workspace_text = self.workspace_edit.text().strip()
        key_text = self.key_edit.text().strip()
        errors = []
        if not workspace_text:
            errors.append(tr("请选择工作区"))
        else:
            workspace = Path(workspace_text).expanduser()
            try:
                workspace.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                errors.append(tr("无法创建工作区：{error}", error=exc))
        if not key_text:
            errors.append(tr("请选择或生成 SSH 私钥"))
        else:
            result = SshService.validate_private_key(Path(key_text).expanduser())
            if not result.ok:
                errors.append(result.message)
        if not self.git_name_edit.text().strip():
            errors.append(tr("请填写版本作者姓名"))
        email = self.git_email_edit.text().strip()
        if not email or "@" not in email:
            errors.append(tr("请填写有效的版本作者邮箱"))
        if errors:
            QMessageBox.warning(
                self, tr("设置尚未完成"), "\n".join(f"• {item}" for item in errors)
            )
            return
        self.accept()

    def apply_to(self, settings: AppSettings) -> None:
        settings.workspace = str(Path(self.workspace_edit.text()).expanduser().resolve())
        settings.ssh_key_path = str(Path(self.key_edit.text()).expanduser().resolve())
        settings.git_user_name = self.git_name_edit.text().strip()
        settings.git_user_email = self.git_email_edit.text().strip()
        settings.auto_update_enabled = self.auto_check.isChecked()
        settings.auto_update_minutes = self.minutes_spin.value()
        settings.language = normalize_language(self.language_combo.currentData())
