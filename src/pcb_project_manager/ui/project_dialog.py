from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from pcb_project_manager.i18n import tr
from pcb_project_manager.models import DEFAULT_BASE_BRANCH, ProjectConfig, suggested_folder
from pcb_project_manager.services.git_service import GitServiceError, normalize_github_ssh_url


class ProjectDialog(QDialog):
    def __init__(
        self,
        project: Optional[ProjectConfig] = None,
        parent=None,
        *,
        repository_locked: bool = False,
    ) -> None:
        super().__init__(parent)
        self._project = project
        self.setWindowTitle(tr("编辑项目") if project else tr("添加 GitHub 项目"))
        self.setMinimumWidth(560)

        self.name_edit = QLineEdit(project.name if project else "")
        self.name_edit.setPlaceholderText(tr("例如：主控板"))
        self.url_edit = QLineEdit(project.ssh_url if project else "")
        self.url_edit.setPlaceholderText("git@github.com:organization/repository.git")
        self.folder_edit = QLineEdit(project.folder if project else "")
        self.folder_edit.setPlaceholderText(tr("工作区中的文件夹名称"))
        self.enabled_check = QCheckBox(tr("包含在批量操作和自动更新中"))
        self.enabled_check.setChecked(project.enabled if project else True)
        if repository_locked:
            lock_message = tr("项目已下载。为防止上传到错误仓库，此项已锁定。")
            self.url_edit.setReadOnly(True)
            self.folder_edit.setReadOnly(True)
            self.url_edit.setToolTip(lock_message)
            self.folder_edit.setToolTip(lock_message)

        hint = QLabel(
            tr(
                "支持粘贴 GitHub HTTPS 地址；保存时会转换为 SSH 地址。"
                "所有 Feature 更新都会统一 Rebase 到最新的 origin/devel。"
            )
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #657087;")

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow(tr("项目名称 *"), self.name_edit)
        form.addRow(tr("GitHub 地址 *"), self.url_edit)
        form.addRow(tr("本地文件夹 *"), self.folder_edit)
        form.addRow("", self.enabled_check)

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Save).setText(tr("保存"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("取消"))
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self.name_edit.textEdited.connect(self._suggest_folder)
        self.folder_edit.textEdited.connect(self._mark_folder_edited)
        self._folder_was_edited = bool(project)

    def _mark_folder_edited(self) -> None:
        self._folder_was_edited = True

    def _suggest_folder(self, value: str) -> None:
        if not self._folder_was_edited:
            self.folder_edit.setText(suggested_folder(value))

    @staticmethod
    def _normalize_github_url(value: str) -> str:
        value = value.strip()
        prefixes = ("https://github.com/", "http://github.com/")
        for prefix in prefixes:
            if value.lower().startswith(prefix):
                remainder = value[len(prefix) :].strip("/")
                if remainder:
                    return f"git@github.com:{remainder}"
        return value

    def _validate_and_accept(self) -> None:
        self.url_edit.setText(self._normalize_github_url(self.url_edit.text()))
        project = self.project()
        errors = project.validate()
        try:
            project.ssh_url = normalize_github_ssh_url(project.ssh_url)
            self.url_edit.setText(project.ssh_url)
        except GitServiceError as exc:
            if exc.error_code == "invalid_github_ssh_url":
                errors.append(
                    tr("请输入 GitHub SSH 地址，例如 git@github.com:owner/repository.git")
                )
            else:
                errors.append(str(exc))
        if errors:
            QMessageBox.warning(
                self, tr("请检查项目设置"), "\n".join(f"• {item}" for item in errors)
            )
            return
        self.accept()

    def project(self) -> ProjectConfig:
        values = dict(
            name=self.name_edit.text(),
            ssh_url=self.url_edit.text(),
            folder=self.folder_edit.text(),
            base_branch=DEFAULT_BASE_BRANCH,
            enabled=self.enabled_check.isChecked(),
        )
        if self._project is not None:
            values["project_id"] = self._project.project_id
        return ProjectConfig(**values)
