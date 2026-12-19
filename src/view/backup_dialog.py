"""备份与恢复管理弹窗。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    LineEdit,
    ListWidget,
    MessageBoxBase,
    PrimaryPushButton,
    PushButton,
    SpinBox,
    StrongBodyLabel,
    SubtitleLabel,
    SwitchButton,
)

from src.common.backup_manager import BackupManager
from src.core.value_object import BackupInfo


class BackupDialog(MessageBoxBase):
    """展示备份设置、备份列表并提供备份/恢复操作的弹窗。

    弹窗只负责界面展示与发出用户操作信号，具体配置读写与备份恢复由
    ``SettingPresenter`` 协调 ``BackupManager`` 完成。

    Signals:
        backup_now_requested: 用户点击“立即备份”。
        restore_requested: 用户请求恢复所选的备份文件（参数为备份路径字符串）。
        change_path_requested: 用户点击“更改路径”。
        open_folder_requested: 用户点击“打开备份目录”。
        auto_backup_changed: 用户切换启动自动备份开关。
        retention_changed: 用户修改备份保留份数。
    """

    backup_now_requested = Signal()
    restore_requested = Signal(str)
    change_path_requested = Signal()
    open_folder_requested = Signal()
    auto_backup_changed = Signal(bool)
    retention_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backups: list[BackupInfo] = []

        self.title_label = SubtitleLabel("备份与恢复", self.widget)
        self.description_label = CaptionLabel(
            "备份使用 SQLite 在线备份接口，可在不影响数据库的情况下生成完整副本。"
            "恢复会用所选备份覆盖当前数据库，并在恢复前自动备份当前数据。",
            self.widget,
        )
        self.description_label.setWordWrap(True)

        # 备份路径
        self.path_title_label = StrongBodyLabel("备份路径", self.widget)
        self.path_edit = LineEdit(self.widget)
        self.path_edit.setReadOnly(True)
        self.change_path_button = PushButton("更改路径", self.widget)
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.change_path_button)

        # 自动备份与保留份数
        self.auto_switch = SwitchButton(self.widget)
        self.auto_switch.setOnText("开启")
        self.auto_switch.setOffText("关闭")
        auto_label = BodyLabel("启动时自动备份（每天最多一次）", self.widget)
        auto_row = QHBoxLayout()
        auto_row.setSpacing(8)
        auto_row.addWidget(auto_label)
        auto_row.addStretch(1)
        auto_row.addWidget(self.auto_switch)

        self.retention_spin = SpinBox(self.widget)
        self.retention_spin.setRange(3, 200)
        self.retention_spin.setSuffix(" 份")
        retention_label = BodyLabel(
            "备份保留份数（超出后自动清理最旧的备份）", self.widget
        )
        retention_row = QHBoxLayout()
        retention_row.setSpacing(8)
        retention_row.addWidget(retention_label)
        retention_row.addStretch(1)
        retention_row.addWidget(self.retention_spin)

        # 操作按钮
        self.backup_now_button = PrimaryPushButton("立即备份", self.widget)
        self.open_folder_button = PushButton("打开备份目录", self.widget)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addWidget(self.backup_now_button)
        action_row.addWidget(self.open_folder_button)
        action_row.addStretch(1)

        # 备份列表
        self.list_title_label = StrongBodyLabel("已有备份", self.widget)
        self.backup_list = ListWidget(self.widget)
        self.backup_list.setMinimumHeight(220)
        self.restore_button = PushButton("恢复所选备份", self.widget)
        self.restore_button.setEnabled(False)
        self.status_label = CaptionLabel("", self.widget)
        self.status_label.setWordWrap(True)

        restore_row = QHBoxLayout()
        restore_row.setSpacing(8)
        restore_row.addWidget(self.restore_button)
        restore_row.addStretch(1)

        layout = QVBoxLayout()
        layout.setSpacing(10)
        layout.addWidget(self.title_label)
        layout.addWidget(self.description_label)
        layout.addWidget(self.path_title_label)
        layout.addLayout(path_row)
        layout.addLayout(auto_row)
        layout.addLayout(retention_row)
        layout.addLayout(action_row)
        layout.addWidget(self.list_title_label)
        layout.addWidget(self.backup_list, 1)
        layout.addLayout(restore_row)
        layout.addWidget(self.status_label)
        self.viewLayout.addLayout(layout)

        self.yesButton.setText("关闭")
        self.cancelButton.hide()
        self.widget.setMinimumWidth(640)
        self.widget.setMinimumHeight(560)
        self._connect_signals()

    def _connect_signals(self) -> None:
        """连接内部控件信号。"""
        self.backup_now_button.clicked.connect(self.backup_now_requested.emit)
        self.change_path_button.clicked.connect(self.change_path_requested.emit)
        self.open_folder_button.clicked.connect(self.open_folder_requested.emit)
        self.restore_button.clicked.connect(self._on_restore_clicked)
        self.auto_switch.checkedChanged.connect(self.auto_backup_changed.emit)
        self.retention_spin.valueChanged.connect(self.retention_changed.emit)
        self.backup_list.currentItemChanged.connect(self._on_selection_changed)

    def set_backup_path(self, path: str) -> None:
        """更新显示的备份目录路径。"""
        self.path_edit.setText(path)
        self.path_edit.setToolTip(path)

    def set_auto_enabled(self, enabled: bool) -> None:
        """更新启动自动备份开关状态。"""
        self.auto_switch.setChecked(enabled)

    def set_retention(self, count: int) -> None:
        """更新备份保留份数。"""
        self.retention_spin.setValue(count)

    def set_backups(self, backups: list[BackupInfo]) -> None:
        """刷新备份列表。"""
        self._backups = list(backups)
        self.backup_list.clear()
        if not backups:
            item = QListWidgetItem("暂无备份文件，点击“立即备份”创建第一份备份")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.backup_list.addItem(item)
            self.restore_button.setEnabled(False)
            return
        for info in backups:
            text = (
                f"{info.created_at:%Y-%m-%d %H:%M:%S}    "
                f"{BackupManager.reason_label(info.reason)}    "
                f"{self._format_size(info.size_bytes)}    {info.name}"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, str(info.path))
            self.backup_list.addItem(item)
        self.backup_list.setCurrentRow(0)
        self.restore_button.setEnabled(True)

    def selected_backup_path(self) -> Path | None:
        """返回当前选中的备份文件路径，未选择时返回 None。"""
        item = self.backup_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        if not value:
            return None
        return Path(str(value))

    def set_status(self, text: str) -> None:
        """更新弹窗内的状态提示文字。"""
        self.status_label.setText(text)

    def set_busy(self, is_busy: bool) -> None:
        """在备份/恢复过程中禁用操作控件。"""
        for widget in (
            self.backup_now_button,
            self.restore_button,
            self.change_path_button,
            self.open_folder_button,
            self.auto_switch,
            self.retention_spin,
            self.backup_list,
        ):
            widget.setEnabled(not is_busy)
        if not is_busy:
            self.restore_button.setEnabled(bool(self._backups))

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """把字节数格式化为易读的大小文本。"""
        size = float(size_bytes)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
            size /= 1024
        return f"{size_bytes} B"

    def _on_selection_changed(self, *_args: object) -> None:
        """根据列表选中项启用或禁用恢复按钮。"""
        has_selection = self.selected_backup_path() is not None
        if self.restore_button.isEnabled() != has_selection:
            self.restore_button.setEnabled(has_selection)

    def _on_restore_clicked(self) -> None:
        """点击“恢复所选备份”时发出请求信号。"""
        path = self.selected_backup_path()
        if path is None:
            self.set_status("请先在列表中选择一个备份文件。")
            return
        self.restore_requested.emit(str(path))
