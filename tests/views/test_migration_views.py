"""DatabaseMigrationDialog / SchemaInfoDialog 视图测试。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QWidget
from qfluentwidgets import ListWidget

from src.common.database.migrate.types import MigrationProgress
from src.core.value_object import MigrationHistoryItem, MigrationStatusInfo
from src.view.migration_dialog import MigrationDialog
from src.view.schema_info_dialog import SchemaInfoDialog


class TestMigrationDialog:
    def test_progress_and_version_transition(self, qapp, tmp_path: Path):
        dialog = MigrationDialog()
        dialog.set_version_transition(1, 2)
        assert "v1 → v2" in dialog.version_label.text()
        backup_path = tmp_path / "before_migrate.db"
        dialog.set_progress(
            MigrationProgress(
                stage="migrate",
                step_index=1,
                step_total=2,
                from_version=1,
                to_version=2,
                message="正在执行升级 1/2：测试步骤",
                backup_path=backup_path,
            )
        )
        assert dialog.status_label.text() == "正在执行升级 1/2：测试步骤"
        assert dialog.progress_bar.maximum() == 2
        assert dialog.progress_bar.value() == 1
        assert str(backup_path) in dialog.backup_label.text()
        dialog.close()

    def test_failure_shows_backup_and_exit_buttons(self, qapp, tmp_path: Path):
        dialog = MigrationDialog()
        backup_path = tmp_path / "before_migrate.db"
        dialog.show_failure("模拟升级失败", backup_path)
        assert dialog.title_label.text() == "数据库结构升级失败"
        assert "模拟升级失败" in dialog.error_label.text()
        assert dialog.exit_button.isHidden() is False
        assert dialog.open_backup_button.isHidden() is False
        assert dialog._is_busy is False
        dialog.close()

    def test_fatal_hides_progress_and_backup(self, qapp):
        dialog = MigrationDialog()
        dialog.show_fatal("数据库结构检查失败", "版本过新")
        assert dialog.title_label.text() == "数据库结构检查失败"
        assert dialog.status_label.text() == "版本过新"
        assert dialog.progress_bar.isHidden() is True
        assert dialog.exit_button.isHidden() is False
        assert dialog._is_busy is False
        dialog.close()


class TestSchemaInfoDialog:
    def test_shows_status_and_history(self, qapp, tmp_path: Path):
        info = MigrationStatusInfo(
            database_file=tmp_path / "database.db",
            current_version=2,
            target_version=2,
            pending_count=0,
            is_legacy=False,
            is_up_to_date=True,
            history=(
                MigrationHistoryItem(
                    from_version=1,
                    to_version=2,
                    description="升级说明",
                    applied_at="2026-12-21 10:00:00",
                    app_version="1.10.12",
                    duration_ms=123,
                    backup_path="C:/backup/before_migrate.db",
                ),
            ),
        )
        parent = QWidget()
        dialog = SchemaInfoDialog(info, parent)
        assert dialog.findChildren(type(dialog.open_backup_button))
        assert isinstance(dialog.history_list, ListWidget)
        assert dialog.history_list.count() == 1
        assert dialog.status_info is info
        dialog.close()
        parent.close()
