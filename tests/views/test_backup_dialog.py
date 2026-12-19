"""BackupDialog 视图测试。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from src.core.value_object import BackupInfo
from src.view.backup_dialog import BackupDialog


def _infos(tmp_path: Path) -> list[BackupInfo]:
    first = tmp_path / "SimpleWMS_backup_20261220_100000_manual.db"
    second = tmp_path / "SimpleWMS_backup_20261219_090000_auto.db"
    first.write_bytes(b"x" * 1024)
    second.write_bytes(b"y" * 2048)
    return [
        BackupInfo(first, datetime(2026, 12, 20, 10, 0, 0), 1024, "manual"),
        BackupInfo(second, datetime(2026, 12, 19, 9, 0, 0), 2048, "auto"),
    ]


class TestBackupDialog:
    def test_settings_and_empty_backup_list(self, qapp):
        parent = QWidget()
        dialog = BackupDialog(parent)
        dialog.set_backup_path("C:/backup")
        dialog.set_auto_enabled(False)
        dialog.set_retention(12)
        dialog.set_backups([])
        assert dialog.path_edit.text() == "C:/backup"
        assert dialog.path_edit.isReadOnly() is True
        assert dialog.auto_switch.isChecked() is False
        assert dialog.retention_spin.value() == 12
        assert dialog.backup_list.count() == 1
        assert dialog.backup_list.item(0).flags() == Qt.ItemFlag.NoItemFlags
        assert dialog.restore_button.isEnabled() is False
        assert dialog.selected_backup_path() is None
        dialog.close()

    def test_list_selection_and_signals(self, qapp, tmp_path: Path):
        parent = QWidget()
        dialog = BackupDialog(parent)
        infos = _infos(tmp_path)
        received: list[object] = []
        dialog.backup_now_requested.connect(lambda: received.append("backup"))
        dialog.change_path_requested.connect(lambda: received.append("path"))
        dialog.open_folder_requested.connect(lambda: received.append("folder"))
        dialog.auto_backup_changed.connect(received.append)
        dialog.retention_changed.connect(received.append)
        dialog.restore_requested.connect(received.append)
        dialog.set_backups(infos)

        assert dialog.backup_list.count() == 2
        assert dialog.restore_button.isEnabled() is True
        assert dialog.selected_backup_path() == infos[0].path
        text = dialog.backup_list.item(0).text()
        assert "手动备份" in text and "1.0 KB" in text

        dialog.backup_now_button.click()
        dialog.change_path_button.click()
        dialog.open_folder_button.click()
        dialog.auto_switch.setChecked(True)
        dialog.retention_spin.setValue(10)
        dialog.restore_button.click()
        assert "backup" in received
        assert "path" in received
        assert "folder" in received
        assert str(infos[0].path) in received

        dialog.set_busy(True)
        assert dialog.backup_now_button.isEnabled() is False
        assert dialog.restore_button.isEnabled() is False
        dialog.set_busy(False)
        assert dialog.restore_button.isEnabled() is True
        dialog.set_status("状态提示")
        assert dialog.status_label.text() == "状态提示"
        dialog.close()

    def test_restore_without_selection_shows_status(self, qapp):
        parent = QWidget()
        dialog = BackupDialog(parent)
        dialog.set_backups([])
        dialog._on_restore_clicked()
        assert "请先" in dialog.status_label.text()
        dialog.close()
