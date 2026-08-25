from __future__ import annotations

from pathlib import Path
from typing import Sequence

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from pcb_project_manager.i18n import tr

_SENSITIVE_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "credentials",
    "credentials.json",
    "secrets.json",
}
_SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".kdbx"}


class CommitDialog(QDialog):
    """Review every changed path before the app stages and commits it."""

    def __init__(
        self, project_name: str, repository: Path, changes: Sequence[object], parent=None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("确认 Commit & Push"))
        self.resize(720, 500)

        intro = QLabel(
            tr(
                "以下是“{project}”中将通过 Commit & Push 提交并上传的全部磁盘更改。"
                "请确认没有私钥、密码或不应分享的临时文件。",
                project=project_name,
            )
        )
        intro.setWordWrap(True)

        save_note = QLabel(
            tr(
                "本工具只能提交已经写入磁盘的内容。"
                "请先在编辑软件中保存全部文件，最好关闭对应工程，再检查下面的列表。"
            )
        )
        save_note.setWordWrap(True)
        save_note.setStyleSheet(
            "background: #eef4ff; color: #31558f; padding: 9px; border-radius: 6px;"
        )

        self.change_tree = QTreeWidget()
        self.change_tree.setHeaderLabels([tr("状态"), tr("文件"), tr("提醒")])
        self.change_tree.setRootIsDecorated(False)
        self.change_tree.header().resizeSection(0, 90)
        self.change_tree.header().resizeSection(1, 410)
        self.change_tree.header().setStretchLastSection(True)
        warnings = 0
        for change in changes:
            path = str(getattr(change, "path", ""))
            code = str(getattr(change, "code", ""))
            warning = self._warning_for(repository, path)
            item = QTreeWidgetItem([self._friendly_status(code), path, warning])
            if warning:
                warnings += 1
                for column in range(3):
                    item.setForeground(column, QColor("#b42318"))
            self.change_tree.addTopLevelItem(item)

        self.message_edit = QLineEdit()
        self.message_edit.setPlaceholderText(
            tr("简要说明本次更改，例如：更新 USB-C 电源与 PCB 布线")
        )
        self.confirm_check = QCheckBox(
            tr("我已检查上述文件，同意提交全部更改并上传当前 Feature")
        )

        if warnings:
            warning_label = QLabel(
                tr(
                    "发现 {count} 个可能敏感或体积较大的文件，请在继续前认真检查。",
                    count=warnings,
                )
            )
            warning_label.setWordWrap(True)
            warning_label.setStyleSheet(
                "background: #fff0ed; color: #9f241b; padding: 9px; border-radius: 6px;"
            )
        else:
            warning_label = QLabel(tr("未发现常见密钥文件；仍请确认列表内容。"))
            warning_label.setStyleSheet("color: #657087;")

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Save).setText(tr("Commit && Push"))
        buttons.button(QDialogButtonBox.Save).setAccessibleName(tr("Commit & Push"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("取消"))
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(save_note)
        layout.addWidget(self.change_tree, 1)
        layout.addWidget(warning_label)
        layout.addWidget(QLabel(tr("版本说明 *")))
        layout.addWidget(self.message_edit)
        layout.addWidget(self.confirm_check)
        layout.addWidget(buttons)

    @staticmethod
    def _friendly_status(code: str) -> str:
        if code == "??":
            return tr("新增")
        if "D" in code:
            return tr("删除")
        if "R" in code:
            return tr("重命名")
        if "A" in code:
            return tr("新增")
        if "M" in code:
            return tr("修改")
        return code.strip() or tr("更改")

    @staticmethod
    def _warning_for(repository: Path, relative_path: str) -> str:
        path = Path(relative_path)
        name = path.name.casefold()
        if name in _SENSITIVE_NAMES or path.suffix.casefold() in _SENSITIVE_SUFFIXES:
            return tr("可能包含密钥或凭证")
        if any(word in name for word in ("secret", "password", "credential", "token")):
            return tr("文件名可能涉及敏感信息")
        try:
            size = (repository / path).stat().st_size
        except OSError:
            size = 0
        if size > 50 * 1024 * 1024:
            return tr("大文件（{size:.1f} MB）", size=size / 1024 / 1024)
        return ""

    def _validate_and_accept(self) -> None:
        message = self.message_edit.text().strip()
        if not message:
            QMessageBox.warning(self, tr("需要版本说明"), tr("请用一句话说明本次更改。"))
            return
        if "\n" in message or "\r" in message or len(message) > 200:
            QMessageBox.warning(
                self,
                tr("版本说明无效"),
                tr("版本说明应为不超过 200 字的一行文字。"),
            )
            return
        if not self.confirm_check.isChecked():
            QMessageBox.warning(
                self, tr("请先检查文件"), tr("确认文件列表后，请勾选检查确认框。")
            )
            return
        self.accept()

    def commit_message(self) -> str:
        return self.message_edit.text().strip()
