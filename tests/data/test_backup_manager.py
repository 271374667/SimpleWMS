"""BackupManager 测试：备份创建、列表、自动备份、清理与恢复。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.common.backup_manager import BackupError, BackupManager
from src.config import cfg
from src.core.constant import DATABASE_FILE


class TestBackupManager:
    def test_reason_label(self):
        assert BackupManager.reason_label("manual") == "手动备份"
        assert BackupManager.reason_label("unknown") == "unknown"

    def test_create_backup_and_list(self, inventory_factory):
        inventory_factory(item_name="备份衣")
        manager = BackupManager()
        info = manager.create_backup("manual")

        assert info.path.exists()
        assert info.reason == "manual"
        assert info.size_bytes > 0
        backups = manager.list_backups()
        assert [backup.path for backup in backups] == [info.path]
        assert backups[0].created_at == info.created_at

    def test_same_second_backups_get_unique_names(self, inventory_factory):
        inventory_factory()
        manager = BackupManager()
        first = manager.create_backup("manual")
        second = manager.create_backup("manual")
        assert first.path != second.path
        assert len(manager.list_backups()) == 2

    def test_prune_old_backups_by_retention(self, inventory_factory):
        inventory_factory()
        manager = BackupManager()
        for _ in range(4):
            manager.create_backup("manual")
        assert len(manager.list_backups()) == 4
        manager.prune_old_backups(keep=2)
        assert len(manager.list_backups()) == 2

    def test_create_auto_backup_once_per_day(self, inventory_factory):
        inventory_factory()
        manager = BackupManager()
        cfg.set(cfg.backup_auto_enabled, True)

        first = manager.create_auto_backup_if_needed()
        assert first is not None and first.reason == "auto"
        assert manager.create_auto_backup_if_needed() is None
        assert len(manager.list_backups()) == 1

        cfg.set(cfg.backup_auto_enabled, False)
        assert manager.create_auto_backup_if_needed() is None

    def test_auto_backup_skips_when_database_missing(self, tmp_path: Path):
        manager = BackupManager(
            database_file=tmp_path / "missing.db", backup_dir=tmp_path / "backup"
        )
        assert manager.create_auto_backup_if_needed() is None

    def test_create_backup_missing_database_raises(self, tmp_path: Path):
        manager = BackupManager(
            database_file=tmp_path / "missing.db", backup_dir=tmp_path / "backup"
        )
        with pytest.raises(BackupError, match="数据库文件不存在"):
            manager.create_backup("manual")

    def test_restore_backup_replaces_database_and_snapshots_current(
        self, inventory_factory, session
    ):
        from src.common.database.entity import model

        keep = inventory_factory(item_name="备份内商品")
        keep_id = keep.id
        manager = BackupManager()
        backup = manager.create_backup("manual")

        extra = inventory_factory(item_name="备份后新增")
        extra_id = extra.id
        assert session.query(model.Inventory).count() == 2

        pre_restore = manager.restore_backup(backup.path)
        assert pre_restore.reason == "before_restore"
        assert pre_restore.path.exists()

        session.expire_all()
        ids = {item.id for item in session.query(model.Inventory).all()}
        assert keep_id in ids
        assert extra_id not in ids
        assert DATABASE_FILE.exists()
        assert not Path(f"{DATABASE_FILE}.restore.tmp").exists()

    def test_restore_missing_or_invalid_backup_raises_and_keeps_database(
        self, tmp_path: Path, inventory_factory, session
    ):
        from src.common.database.entity import model

        inventory_factory(item_name="原有数据")
        manager = BackupManager()
        with pytest.raises(BackupError, match="不存在"):
            manager.restore_backup(tmp_path / "missing.db")

        invalid = tmp_path / "invalid.db"
        invalid.write_text("not a sqlite database", encoding="utf-8")
        with pytest.raises(BackupError):
            manager.restore_backup(invalid)

        incomplete = tmp_path / "incomplete.db"
        conn = sqlite3.connect(str(incomplete))
        conn.execute("CREATE TABLE foo (id INTEGER)")
        conn.commit()
        conn.close()
        with pytest.raises(BackupError, match="缺少数据表"):
            manager.restore_backup(incomplete)

        session.expire_all()
        assert session.query(model.Inventory).count() == 1
