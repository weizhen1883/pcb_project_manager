from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pcb_project_manager.i18n import tr


class HistoryWidget(QWidget):
    refresh_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #657087;")

        self.refresh_button = QPushButton(tr("刷新 History"))
        self.refresh_button.clicked.connect(self.refresh_requested)

        top_row = QHBoxLayout()
        top_row.addWidget(self.status_label, 1)
        top_row.addWidget(self.refresh_button)

        self.history_tree = QTreeWidget()
        self.history_tree.setObjectName("historyTree")
        self.history_tree.setHeaderLabels(
            [tr("时间"), tr("作者"), tr("说明"), tr("分支 / Tag"), tr("Commit")]
        )
        self.history_tree.setRootIsDecorated(False)
        self.history_tree.setAlternatingRowColors(True)
        header = self.history_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.addLayout(top_row)
        layout.addWidget(self.history_tree, 1)

        self.show_no_selection()

    def _clear(self) -> None:
        self.history_tree.clear()

    def _set_neutral_status(self) -> None:
        self.status_label.setStyleSheet("color: #657087;")

    def show_no_selection(self) -> None:
        self._clear()
        self._set_neutral_status()
        self.refresh_button.setEnabled(False)
        self.status_label.setText(tr("选择一个已下载项目以查看 History。"))

    def show_not_cloned(self) -> None:
        self._clear()
        self._set_neutral_status()
        self.refresh_button.setEnabled(False)
        self.status_label.setText(tr("项目尚未下载，暂无 History。"))

    def show_loading(self, project_name: str) -> None:
        self._clear()
        self._set_neutral_status()
        self.refresh_button.setEnabled(False)
        self.status_label.setText(
            tr("正在读取 {project} 的最近提交…", project=project_name)
        )

    def show_error(self, message: str) -> None:
        self._clear()
        self.refresh_button.setEnabled(True)
        self.status_label.setText(tr("无法读取 History：{error}", error=message))
        self.status_label.setStyleSheet("color: #b42318;")

    def show_entries(self, entries: Sequence[object]) -> None:
        self._clear()
        self.refresh_button.setEnabled(True)
        self._set_neutral_status()
        if not entries:
            self.status_label.setText(tr("当前项目还没有 Git 提交。"))
            return
        self.status_label.setText(tr("最近 {count} 条提交（最新在前）", count=len(entries)))
        for entry in entries:
            authored_at = str(getattr(entry, "authored_at", ""))
            display_time = authored_at.replace("T", " ")[:16]
            commit = str(getattr(entry, "commit", ""))
            item = QTreeWidgetItem(
                [
                    display_time,
                    str(getattr(entry, "author", "")),
                    str(getattr(entry, "subject", "")),
                    str(getattr(entry, "refs", "")),
                    str(getattr(entry, "short_commit", "")),
                ]
            )
            item.setToolTip(0, authored_at)
            item.setToolTip(2, str(getattr(entry, "subject", "")))
            item.setToolTip(3, str(getattr(entry, "refs", "")))
            item.setToolTip(4, commit)
            self.history_tree.addTopLevelItem(item)
