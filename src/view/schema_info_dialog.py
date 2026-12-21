"""数据库结构版本与迁移历史查看弹窗。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    ListWidget,
    MessageBoxBase,
    PrimaryPushButton,
    StrongBodyLabel,
    SubtitleLabel,
)

from src.core.value_object import MigrationStatusInfo


class SchemaInfoDialog(MessageBoxBase):
    """展示当前数据库结构版本及历史升级记录。"""

    def __init__(
        self,
        status_info: MigrationStatusInfo,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.status_info = status_info

        self.title_label = SubtitleLabel("数据库结构版本", self.widget)
        current = (
            "全新/未初始化"
            if status_info.current_version is None
            else f"v{status_info.current_version}"
        )
        self.version_label = BodyLabel(
            f"当前结构版本：{current}（软件支持最高 v{status_info.target_version}）",
            self.widget,
        )
        if status_info.is_legacy:
            state_text = "旧版数据库（将在下次启动迁移时纳入 v1 基线）"
        elif status_info.is_up_to_date:
            state_text = "已是最新结构版本"
        else:
            state_text = f"仍有 {status_info.pending_count} 个升级步骤待执行"
        self.state_label = BodyLabel(f"状态：{state_text}", self.widget)
        self.database_label = CaptionLabel(
            f"数据库文件：{status_info.database_file}", self.widget
        )
        self.database_label.setWordWrap(True)

        self.history_title_label = StrongBodyLabel("迁移历史", self.widget)
        self.history_list = ListWidget(self.widget)
        self.history_list.setMinimumHeight(180)
        if not status_info.history:
            placeholder = QListWidgetItem("暂无迁移历史记录")
            placeholder.setFlags(placeholder.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.history_list.addItem(placeholder)
        for record in reversed(status_info.history):
            backup_text = (
                f" | 备份：{record.backup_path}" if record.backup_path else ""
            )
            self.history_list.addItem(
                QListWidgetItem(
                    f"v{record.from_version} → v{record.to_version} | "
                    f"{record.applied_at} | {record.duration_ms} ms | "
                    f"{record.description}{backup_text}"
                )
            )

        self.open_backup_button = PrimaryPushButton("打开备份目录", self.widget)
        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        button_row.addStretch(1)
        button_row.addWidget(self.open_backup_button)

        layout = QVBoxLayout()
        layout.setSpacing(10)
        layout.addWidget(self.title_label)
        layout.addWidget(self.version_label)
        layout.addWidget(self.state_label)
        layout.addWidget(self.database_label)
        layout.addWidget(self.history_title_label)
        layout.addWidget(self.history_list, 1)
        layout.addLayout(button_row)
        self.viewLayout.addLayout(layout)

        self.yesButton.setText("关闭")
        self.cancelButton.hide()
        self.widget.setMinimumWidth(640)
        self.widget.setMinimumHeight(420)
