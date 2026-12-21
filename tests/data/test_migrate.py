"""数据库结构版本检测、迁移链路、备份与回滚测试。"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import ClassVar

import pytest

from src.common.database.migrate import (
    CURRENT_SCHEMA_VERSION,
    LegacySchemaError,
    Migrate,
    Migration,
    MigrationBackupError,
    MigrationChainGapError,
    MigrationContext,
    MigrationRegistry,
    MigrationStepError,
    SchemaTooNewError,
)

V1_SCHEMA_SQL = """
CREATE TABLE batch (
    id INTEGER NOT NULL,
    is_active INTEGER NOT NULL,
    batch_serial_number VARCHAR(9) NOT NULL,
    batch_name VARCHAR(16) NOT NULL,
    created_time DATETIME NOT NULL,
    PRIMARY KEY (id)
);
CREATE TABLE wave (
    id INTEGER NOT NULL,
    is_active INTEGER NOT NULL,
    wave_serial_number VARCHAR(11) NOT NULL,
    wave_name VARCHAR(16) NOT NULL,
    created_time DATETIME NOT NULL,
    PRIMARY KEY (id)
);
CREATE TABLE inventory (
    id INTEGER NOT NULL,
    is_active INTEGER NOT NULL,
    item_name VARCHAR(16) NOT NULL,
    price FLOAT NOT NULL,
    brand VARCHAR(16) NOT NULL,
    is_sold INTEGER NOT NULL,
    return_times INTEGER NOT NULL,
    batch_id INTEGER NOT NULL,
    wave_id INTEGER,
    PRIMARY KEY (id),
    FOREIGN KEY(batch_id) REFERENCES batch (id),
    FOREIGN KEY(wave_id) REFERENCES wave (id)
);
CREATE UNIQUE INDEX ix_batch_batch_serial_number ON batch (batch_serial_number);
CREATE UNIQUE INDEX ix_wave_wave_serial_number ON wave (wave_serial_number);
CREATE INDEX ix_inventory_brand ON inventory (brand);
"""


def _create_v1_database(
    path: Path,
    *,
    drop_inventory_column: str | None = None,
) -> None:
    """创建一个带样例数据的 v1 旧版数据库文件。"""
    schema = V1_SCHEMA_SQL
    if drop_inventory_column is not None:
        schema = schema.replace(f"    {drop_inventory_column} ", "    legacy_removed ")
    connection = sqlite3.connect(str(path))
    try:
        connection.executescript(schema)
        connection.execute(
            "INSERT INTO batch VALUES (1, 1, '202401001', '2024年01月第001批', ?)",
            ("2024-01-01 12:00:00",),
        )
        connection.execute(
            "INSERT INTO wave VALUES (1, 1, '20240101001', '2024年01月01日第001波', ?)",
            ("2024-01-01 13:00:00",),
        )
        connection.execute(
            "INSERT INTO inventory VALUES "
            "(1, 1, '衣', 12.5, '牌', 0, 0, 1, NULL)"
        )
        connection.execute(
            "INSERT INTO inventory VALUES "
            "(2, 1, '裤', 20.0, '牌', 1, 1, 1, 1)"
        )
        connection.commit()
    finally:
        connection.close()


class _FakeBackup:
    """记录备份调用次数的测试备份提供者。"""

    def __init__(self, tmp_path: Path, *, fail: bool = False) -> None:
        self.calls: int = 0
        self.fail: bool = fail
        self.path: Path = tmp_path / "before_migrate.db"

    def create_backup(self) -> Path:
        self.calls += 1
        if self.fail:
            raise RuntimeError("磁盘空间不足")
        self.path.write_bytes(b"backup")
        return self.path


class TestMigrationRegistry:
    def test_registry_covers_all_versions(self):
        registry = Migrate().registry
        registry.validate(CURRENT_SCHEMA_VERSION)
        chain = registry.build_chain(1, CURRENT_SCHEMA_VERSION)
        assert [step.to_version for step in chain] == list(
            range(2, CURRENT_SCHEMA_VERSION + 1)
        )

    def test_registry_reports_missing_step(self):
        class StepOne(Migration):
            from_version: ClassVar[int] = 1
            to_version: ClassVar[int] = 2
            description: ClassVar[str] = "第一步"

            def upgrade(self, context: MigrationContext) -> None:
                return None

        registry = MigrationRegistry([StepOne])
        with pytest.raises(MigrationChainGapError, match="缺少 v2 → v3"):
            registry.validate(3)

    def test_registry_rejects_duplicate_and_jump(self):
        class Jump(Migration):
            from_version: ClassVar[int] = 1
            to_version: ClassVar[int] = 3
            description: ClassVar[str] = "跨版本"

            def upgrade(self, context: MigrationContext) -> None:
                return None

        with pytest.raises(MigrationChainGapError, match="只升级一个版本"):
            MigrationRegistry([Jump])


class TestSchemaDetectorAndMigrate:
    def test_fresh_database_created_at_latest(self, tmp_path: Path):
        db_file = tmp_path / "fresh.db"
        result = Migrate(database_file=db_file).ensure_ready()
        assert result.status == "created"
        assert result.current_version == CURRENT_SCHEMA_VERSION
        state = Migrate(database_file=db_file).inspect()
        assert state.is_up_to_date is True
        assert state.pending == ()
        assert state.current_version == CURRENT_SCHEMA_VERSION

    def test_existing_up_to_date_skips_backup(self, tmp_path: Path):
        db_file = tmp_path / "fresh.db"
        Migrate(database_file=db_file).ensure_ready()
        backup = _FakeBackup(tmp_path)
        result = Migrate(
            database_file=db_file, backup_provider=backup
        ).ensure_ready()
        assert result.status == "up_to_date"
        assert backup.calls == 0

    def test_legacy_v1_is_migrated_to_v2_with_data_preserved(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        backup = _FakeBackup(tmp_path)
        migrate = Migrate(database_file=db_file, backup_provider=backup)
        state = migrate.inspect()
        assert state.is_legacy is True
        assert state.current_version == 1
        assert [step.to_version for step in state.pending] == list(
            range(2, CURRENT_SCHEMA_VERSION + 1)
        )
        progress_events = []
        result = migrate.ensure_ready(progress_callback=progress_events.append)
        assert result.status == "migrated"
        assert result.previous_version == 1
        assert result.current_version == CURRENT_SCHEMA_VERSION
        assert result.backup_path == backup.path
        assert backup.calls == 1
        assert [event.stage for event in progress_events][:2] == ["detect", "backup"]

        connection = sqlite3.connect(str(db_file))
        try:
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(inventory)")
            }
            assert {"price_cents", "created_at", "created_by"}.issubset(columns)
            assert "price" not in columns
            rows = connection.execute(
                "SELECT id, price_cents, created_at, created_by FROM inventory ORDER BY id"
            ).fetchall()
            assert rows == [
                (1, 1250, "2024-01-01 12:00:00", "历史数据"),
                (2, 2000, "2024-01-01 12:00:00", "历史数据"),
            ]
            version = connection.execute(
                "SELECT version FROM schema_version WHERE id = 1"
            ).fetchone()[0]
            assert version == CURRENT_SCHEMA_VERSION
            history = connection.execute(
                "SELECT from_version, to_version, backup_path "
                "FROM schema_migration_history ORDER BY id"
            ).fetchall()
            assert history[-1][0] == CURRENT_SCHEMA_VERSION - 1
            assert history[-1][1] == CURRENT_SCHEMA_VERSION
            assert history[-1][2] == str(backup.path)
            indexes = {
                row[1]
                for row in connection.execute("PRAGMA index_list(inventory)").fetchall()
            }
            assert "ix_inventory_is_sold" in indexes
            assert "ix_inventory_batch_id" in indexes
            assert "ix_inventory_item_brand_price_id" in indexes
            assert "ix_inventory_batch_brand_item_sold_price" in indexes
            assert "ix_inventory_sold_item_brand_price" in indexes
            assert "ix_batch_created_time" in {
                row[1]
                for row in connection.execute("PRAGMA index_list(batch)").fetchall()
            }
        finally:
            connection.close()
        assert migrate.history()[-1].to_version == CURRENT_SCHEMA_VERSION

    def test_second_run_is_noop_without_extra_backup(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        backup = _FakeBackup(tmp_path)
        migrate = Migrate(database_file=db_file, backup_provider=backup)
        migrate.ensure_ready()
        second = migrate.ensure_ready()
        assert second.status == "up_to_date"
        assert backup.calls == 1
        assert len(migrate.history()) == CURRENT_SCHEMA_VERSION - 1

    def test_legacy_missing_column_is_rejected(self, tmp_path: Path):
        db_file = tmp_path / "bad_legacy.db"
        _create_v1_database(db_file, drop_inventory_column="return_times")
        with pytest.raises(LegacySchemaError, match="return_times"):
            Migrate(database_file=db_file).inspect()

    def test_database_newer_than_software_is_rejected(self, tmp_path: Path):
        db_file = tmp_path / "future.db"
        Migrate(database_file=db_file).ensure_ready()
        connection = sqlite3.connect(str(db_file))
        try:
            connection.execute(
                "UPDATE schema_version SET version = 99 WHERE id = 1"
            )
            connection.commit()
        finally:
            connection.close()
        with pytest.raises(SchemaTooNewError, match="v99"):
            Migrate(database_file=db_file).inspect()

    def test_backup_failure_aborts_before_any_write(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        backup = _FakeBackup(tmp_path, fail=True)
        migrate = Migrate(database_file=db_file, backup_provider=backup)
        with pytest.raises(MigrationBackupError, match="备份失败"):
            migrate.ensure_ready()
        connection = sqlite3.connect(str(db_file))
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            assert "schema_version" not in tables
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(inventory)")
            }
            assert "price" in columns and "price_cents" not in columns
        finally:
            connection.close()

    def test_failed_migration_rolls_back_whole_chain(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)

        class StepOne(Migration):
            from_version: ClassVar[int] = 1
            to_version: ClassVar[int] = 2
            description: ClassVar[str] = "创建临时标记表"

            def upgrade(self, context: MigrationContext) -> None:
                context.execute("CREATE TABLE marker_one (id INTEGER PRIMARY KEY)")

        class BrokenStep(Migration):
            from_version: ClassVar[int] = 2
            to_version: ClassVar[int] = 3
            description: ClassVar[str] = "故意失败"

            def upgrade(self, context: MigrationContext) -> None:
                context.execute("CREATE TABLE marker_two (id INTEGER PRIMARY KEY)")
                raise RuntimeError("模拟迁移失败")

        registry = MigrationRegistry([StepOne, BrokenStep])
        backup = _FakeBackup(tmp_path)
        migrate = Migrate(
            database_file=db_file,
            registry=registry,
            target_version=3,
            backup_provider=backup,
        )
        with pytest.raises(MigrationStepError, match="v2 → v3"):
            migrate.ensure_ready()
        assert backup.calls == 1
        connection = sqlite3.connect(str(db_file))
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            assert "schema_version" not in tables
            assert "marker_one" not in tables
            assert "marker_two" not in tables
            row = connection.execute(
                "SELECT item_name, price FROM inventory WHERE id = 1"
            ).fetchone()
            assert row == ("衣", 12.5)
        finally:
            connection.close()

    def test_multi_version_chain_runs_in_order_to_v10(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        migrations: list[type[Migration]] = []
        for version in range(1, 10):
            target = version + 1

            def make_upgrade(to_version: int):
                def upgrade(self, context: MigrationContext) -> None:
                    context.execute(
                        f"CREATE TABLE chain_step_{to_version} (id INTEGER PRIMARY KEY)"
                    )

                return upgrade

            step_type = type(
                f"StepV{target}",
                (Migration,),
                {
                    "from_version": version,
                    "to_version": target,
                    "description": f"升级到 v{target}",
                    "upgrade": make_upgrade(target),
                },
            )
            migrations.append(step_type)
        registry = MigrationRegistry(migrations)
        backup = _FakeBackup(tmp_path)
        migrate = Migrate(
            database_file=db_file,
            registry=registry,
            target_version=10,
            backup_provider=backup,
        )
        result = migrate.ensure_ready()
        assert result.status == "migrated"
        assert result.current_version == 10
        assert result.applied == tuple(range(2, 11))
        assert len(migrate.history()) == 9
        connection = sqlite3.connect(str(db_file))
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            assert {f"chain_step_{version}" for version in range(2, 11)} <= tables
            assert connection.execute(
                "SELECT version FROM schema_version WHERE id = 1"
            ).fetchone()[0] == 10
        finally:
            connection.close()

    def test_fresh_and_migrated_schemas_match(self, tmp_path: Path):
        fresh_file = tmp_path / "fresh.db"
        legacy_file = tmp_path / "legacy.db"
        Migrate(database_file=fresh_file).ensure_ready()
        _create_v1_database(legacy_file)
        Migrate(
            database_file=legacy_file,
            backup_provider=_FakeBackup(tmp_path),
        ).ensure_ready()

        def schema_signature(path: Path) -> dict[str, tuple[tuple[str, ...], tuple[str, ...]]]:
            connection = sqlite3.connect(str(path))
            try:
                result: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
                for table in ("batch", "wave", "inventory"):
                    columns = tuple(
                        sorted(
                            (row[1], row[2], row[3], row[5])
                            for row in connection.execute(
                                f"PRAGMA table_info({table})"
                            )
                        )
                    )
                    indexes = tuple(
                        sorted(
                            row[1]
                            for row in connection.execute(
                                f"PRAGMA index_list({table})"
                            ).fetchall()
                        )
                    )
                    result[table] = (columns, indexes)
                return result
            finally:
                connection.close()

        assert schema_signature(fresh_file) == schema_signature(legacy_file)
