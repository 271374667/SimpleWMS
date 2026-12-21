"""启动时数据库结构升级进度与失败提示弹窗。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QDialog, QHBoxLayout, QProgressBar, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    PrimaryPushButton,
    PushButton,
    SubtitleLabel,
)

from src.common.database.migrate.types import MigrationProgress


class MigrationDialog(QDialog):
    """展示数据库结构升级进度，并在失败时提供备份目录与退出操作。

    Signals:
        open_backup_folder_requested: 用户点击“打开备份目录”。
        exit_requested: 用户在失败态点击“退出软件”。
    """

    open_backup_folder_requested = Signal()
    exit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("SimpleWMS 数据库结构升级")
        self.setModal(True)
        self.setWindowFlags(
            self.windowFlags()
            & ~Qt.WindowType.WindowContextHelpButtonHint
            & ~Qt.WindowType.WindowCloseButtonHint
        )
        self._is_busy: bool = True

        self.title_label = SubtitleLabel("正在升级数据库结构", self)
        self.version_label = BodyLabel("数据库结构版本：准备中...", self)
        self.version_label.setWordWrap(True)
        self.status_label = BodyLabel("正在检查数据库...", self)
        self.status_label.setWordWrap(True)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.backup_label = CaptionLabel("", self)
        self.backup_label.setWordWrap(True)
        self.backup_label.hide()
        self.error_label = BodyLabel("", self)
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        self.open_backup_button = PushButton("打开备份目录", self)
        self.exit_button = PrimaryPushButton("退出软件", self)
        self.exit_button.hide()
        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        button_row.addStretch(1)
        button_row.addWidget(self.open_backup_button)
        button_row.addWidget(self.exit_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)
        layout.addWidget(self.title_label)
        layout.addWidget(self.version_label)
        layout.addWidget(self.status_label)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.backup_label)
        layout.addWidget(self.error_label)
        layout.addLayout(button_row)
        self.setMinimumWidth(520)

        self.open_backup_button.clicked.connect(
            self.open_backup_folder_requested.emit
        )
        self.exit_button.clicked.connect(self.exit_requested.emit)

    def set_version_transition(
        self, current_version: int | None, target_version: int
    ) -> None:
        """设置弹窗展示的版本变化文案。

        Args:
            current_version: 升级前版本。
            target_version: 升级后版本。
        """
        previous = "全新" if current_version is None else f"v{current_version}"
        self.version_label.setText(
            f"数据库结构版本：{previous} → v{target_version}"
        )

    def set_progress(self, progress: MigrationProgress) -> None:
        """根据迁移进度事件刷新弹窗状态。

        Args:
            progress: 迁移进度事件。
        """
        self.status_label.setText(progress.message)
        if progress.stage == "migrate":
            step_total = max(1, progress.step_total)
            self.progress_bar.setRange(0, step_total)
            self.progress_bar.setValue(min(progress.step_index, step_total))
        if progress.backup_path is not None:
            self.show_backup_path(progress.backup_path)

    def show_backup_path(self, backup_path: Path) -> None:
        """展示升级前备份路径。"""
        self.backup_label.setText(f"升级前备份：{backup_path}")
        self.backup_label.setToolTip(str(backup_path))
        self.backup_label.show()

    def show_failure(self, message: str, backup_path: Path | None = None) -> None:
        """切换到失败状态并展示错误原因与备份信息。

        Args:
            message: 面向用户的错误说明。
            backup_path: 升级前备份路径；没有备份时为 None。
        """
        self._is_busy = False
        self.title_label.setText("数据库结构升级失败")
        self.status_label.setText("数据库已保持在升级前状态，可排查后重新启动软件。")
        self.progress_bar.hide()
        if backup_path is not None:
            self.show_backup_path(backup_path)
        self.error_label.setText(message)
        self.error_label.show()
        self.open_backup_button.setVisible(backup_path is not None)
        self.exit_button.show()
        self.adjustSize()

    def show_fatal(self, title: str, message: str) -> None:
        """展示无法开始迁移的致命错误（例如数据库版本过新）。

        Args:
            title: 失败标题。
            message: 失败原因。
        """
        self._is_busy = False
        self.title_label.setText(title)
        self.status_label.setText(message)
        self.status_label.setWordWrap(True)
        self.progress_bar.hide()
        self.error_label.hide()
        self.open_backup_button.hide()
        self.exit_button.show()
        self.adjustSize()

    def set_busy(self, busy: bool) -> None:
        """设置在升级进行中时是否阻止关闭弹窗。"""
        self._is_busy = busy

    def closeEvent(self, event: QCloseEvent) -> None:
        """升级进行中禁止通过关闭窗口中断迁移。"""
        if self._is_busy:
            event.ignore()
            return
        super().closeEvent(event)
