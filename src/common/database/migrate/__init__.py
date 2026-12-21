"""数据库结构版本检测与自动迁移的对外门面。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.common.database.migrate.backup import MigrationBackup
from src.common.database.migrate.detector import SchemaDetector
from src.common.database.migrate.errors import (
    LegacySchemaError,
    MigrationBackupError,
    MigrationChainGapError,
    MigrationError,
    MigrationStepError,
    MigrationVerifyError,
    SchemaTooNewError,
)
from src.common.database.migrate.migration import Migration
from src.common.database.migrate.migration_context import MigrationContext
from src.common.database.migrate.registry import MigrationRegistry
from src.common.database.migrate.runner import MigrationRunner
from src.common.database.migrate.schema_version import (
    CURRENT_SCHEMA_VERSION,
    SchemaVersion,
)
from src.common.database.migrate.types import (
    BackupProvider,
    MigrationProgress,
    MigrationRecord,
    MigrationResult,
    PendingStep,
    ProgressCallback,
    SchemaState,
)
from src.common.database.migrate.versions import MigrationVersions
from src.core import __version__

__all__ = [
    "BackupProvider",
    "CURRENT_SCHEMA_VERSION",
    "LegacySchemaError",
    "Migrate",
    "Migration",
    "MigrationBackupError",
    "MigrationChainGapError",
    "MigrationContext",
    "MigrationError",
    "MigrationProgress",
    "MigrationRecord",
    "MigrationRegistry",
    "MigrationResult",
    "MigrationRunner",
    "MigrationStepError",
    "MigrationVerifyError",
    "PendingStep",
    "ProgressCallback",
    "SchemaState",
    "SchemaTooNewError",
    "SchemaVersion",
    "SchemaDetector",
]


class Migrate:
    """数据库结构迁移的门面类。

    Attributes:
        database_file: 被检查/迁移的数据库文件路径。
        target_version: 目标结构版本。
        registry: 迁移脚本注册表。
        backup_provider: 升级前备份提供者。
    """

    def __init__(
        self,
        database_file: Path | None = None,
        *,
        registry: MigrationRegistry | None = None,
        target_version: int | None = None,
        backup_provider: BackupProvider | None = None,
    ) -> None:
        from src.core.constant import DATABASE_FILE

        self.database_file = database_file or DATABASE_FILE
        self.registry = registry or MigrationVersions.build_registry()
        self.target_version = (
            CURRENT_SCHEMA_VERSION if target_version is None else target_version
        )
        self.registry.validate(self.target_version)
        self.backup_provider = backup_provider or MigrationBackup()

    def inspect(self) -> SchemaState:
        """只读检查当前数据库结构状态。"""
        detector = SchemaDetector(
            database_file=self.database_file,
            registry=self.registry,
            target_version=self.target_version,
        )
        return detector.detect()

    def ensure_ready(
        self,
        progress_callback: ProgressCallback | None = None,
        backup_provider: BackupProvider | None = None,
    ) -> MigrationResult:
        """创建全新数据库或迁移到目标结构版本。

        Args:
            progress_callback: 进度事件回调。
            backup_provider: 覆盖默认升级前备份提供者。

        Returns:
            迁移结果。
        """
        runner = MigrationRunner(
            database_file=self.database_file,
            registry=self.registry,
            target_version=self.target_version,
        )
        return runner.run(
            progress_callback=progress_callback,
            backup_provider=backup_provider or self.backup_provider,
        )

    def history(self) -> list[MigrationRecord]:
        """读取数据库内的迁移历史记录（按执行顺序）。

        Returns:
            迁移历史记录列表；数据库或历史表不存在时返回空列表。
        """
        if not self.database_file.exists():
            return []
        connection = sqlite3.connect(str(self.database_file), timeout=30)
        try:
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (SchemaVersion.HISTORY_TABLE,),
            ).fetchone()
            if exists is None:
                return []
            rows = connection.execute(
                f"""
                SELECT from_version, to_version, description, applied_at,
                       app_version, duration_ms, backup_path
                FROM {SchemaVersion.HISTORY_TABLE}
                ORDER BY id ASC
                """
            ).fetchall()
            return [
                MigrationRecord(
                    from_version=int(row[0]),
                    to_version=int(row[1]),
                    description=str(row[2]),
                    applied_at=str(row[3]),
                    app_version=str(row[4]),
                    duration_ms=int(row[5]),
                    backup_path=None if row[6] is None else str(row[6]),
                )
                for row in rows
            ]
        finally:
            connection.close()

    @staticmethod
    def current_app_version() -> str:
        """返回当前软件版本号。"""
        return __version__
