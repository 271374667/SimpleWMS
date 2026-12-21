"""备份原因标签、结构版本兼容与迁移备份测试。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.common.backup_manager import BackupError, BackupManager
from src.common.database.migrate import CURRENT_SCHEMA_VERSION


class TestBackupSchemaVersionCompatibility:
    def test_new_reason_labels(self):
        assert BackupManager.reason_label("before_migrate") == "数据库升级前自动备份"
        assert BackupManager.reason_label("before_update") == "应用更新前自动备份"

    def test_restore_backup_from_newer_schema_is_rejected(self, tmp_path: Path):
        backup_file = tmp_path / "future_backup.db"
        connection = sqlite3.connect(str(backup_file))
        try:
            connection.executescript(
                """
                CREATE TABLE batch (id INTEGER PRIMARY KEY);
                CREATE TABLE wave (id INTEGER PRIMARY KEY);
                CREATE TABLE inventory (id INTEGER PRIMARY KEY);
                CREATE TABLE schema_version (
                    id INTEGER PRIMARY KEY,
                    version INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    app_version TEXT NOT NULL
                );
                INSERT INTO schema_version VALUES (
                    1, 99, '2026-12-21 10:00:00', '9.9.9'
                );
                """
            )
            connection.commit()
        finally:
            connection.close()
        manager = BackupManager(
            database_file=tmp_path / "current.db",
            backup_dir=tmp_path / "backup",
        )
        with pytest.raises(BackupError, match="更新版本"):
            manager.restore_backup(backup_file)

    def test_restore_old_unversioned_backup_is_allowed(self, tmp_path: Path):
        backup_file = tmp_path / "old_backup.db"
        connection = sqlite3.connect(str(backup_file))
        try:
            connection.executescript(
                """
                CREATE TABLE batch (id INTEGER PRIMARY KEY);
                CREATE TABLE wave (id INTEGER PRIMARY KEY);
                CREATE TABLE inventory (id INTEGER PRIMARY KEY);
                """
            )
            connection.commit()
        finally:
            connection.close()
        manager = BackupManager(
            database_file=tmp_path / "current.db",
            backup_dir=tmp_path / "backup",
        )
        result = manager.restore_backup(backup_file)
        assert result.path == backup_file
        assert manager.database_file.exists()

    def test_current_version_backup_is_allowed(self, tmp_path: Path):
        backup_file = tmp_path / "current_backup.db"
        connection = sqlite3.connect(str(backup_file))
        try:
            connection.executescript(
                """
                CREATE TABLE batch (id INTEGER PRIMARY KEY);
                CREATE TABLE wave (id INTEGER PRIMARY KEY);
                CREATE TABLE inventory (id INTEGER PRIMARY KEY);
                CREATE TABLE schema_version (
                    id INTEGER PRIMARY KEY,
                    version INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    app_version TEXT NOT NULL
                );
                """
            )
            connection.execute(
                "INSERT INTO schema_version VALUES (1, ?, '2026-12-21', '1.10.12')",
                (CURRENT_SCHEMA_VERSION,),
            )
            connection.commit()
        finally:
            connection.close()
        manager = BackupManager(
            database_file=tmp_path / "current.db",
            backup_dir=tmp_path / "backup",
        )
        result = manager.restore_backup(backup_file)
        assert result.path == backup_file
