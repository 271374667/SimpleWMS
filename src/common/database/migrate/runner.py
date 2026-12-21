"""数据库结构迁移执行器：检测、备份、单事务执行与校验。"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import loguru

from src.common.database.migrate.detector import SchemaDetector
from src.common.database.migrate.errors import (
    MigrationBackupError,
    MigrationError,
    MigrationStepError,
    MigrationVerifyError,
)
from src.common.database.migrate.migration import Migration
from src.common.database.migrate.migration_context import MigrationContext
from src.common.database.migrate.registry import MigrationRegistry
from src.common.database.migrate.schema_version import SchemaVersion
from src.common.database.migrate.types import (
    BackupProvider,
    MigrationProgress,
    MigrationResult,
    ProgressCallback,
    SchemaState,
)


class MigrationRunner:
    """执行全新库创建或旧库到目标版本的完整迁移流程。

    Attributes:
        database_file: 被迁移的数据库文件路径。
        registry: 迁移脚本注册表。
        target_version: 目标结构版本。
        detector: 结构版本检测器。
    """

    def __init__(
        self,
        database_file: Path,
        registry: MigrationRegistry,
        target_version: int,
        detector: SchemaDetector | None = None,
    ) -> None:
        self.database_file = database_file
        self.registry = registry
        self.target_version = target_version
        self.detector = detector or SchemaDetector(
            database_file=database_file,
            registry=registry,
            target_version=target_version,
        )

    def run(
        self,
        *,
        progress_callback: ProgressCallback | None = None,
        backup_provider: BackupProvider | None = None,
    ) -> MigrationResult:
        """按需创建全新库或执行从当前版本到目标版本的迁移。

        Args:
            progress_callback: 进度事件回调，在调用线程中同步触发。
            backup_provider: 升级前备份提供者；已有库需要迁移时必须提供。

        Returns:
            迁移结果。

        Raises:
            MigrationError: 迁移链、备份、执行或校验失败。
        """
        started_at = time.perf_counter()
        state = self.detector.detect()
        self._emit(
            progress_callback,
            MigrationProgress(
                stage="detect",
                step_index=0,
                step_total=len(state.pending),
                from_version=state.current_version,
                to_version=self.target_version,
                message="已完成数据库结构检查",
            ),
        )
        if state.is_up_to_date:
            return MigrationResult(
                status="up_to_date",
                previous_version=state.current_version,
                current_version=state.current_version or self.target_version,
                applied=(),
                backup_path=None,
                duration_ms=self._elapsed_ms(started_at),
            )
        if state.needs_initialization:
            return self._create_fresh(state, progress_callback, started_at)
        return self._migrate_existing(
            state, progress_callback, backup_provider, started_at
        )

    def _create_fresh(
        self,
        state: SchemaState,
        progress_callback: ProgressCallback | None,
        started_at: float,
    ) -> MigrationResult:
        """在单事务中创建最新结构并写入目标版本。"""
        steps = max(1, self.target_version - 1)
        connection = self._open_connection()
        try:
            connection.execute("BEGIN IMMEDIATE")
            context = MigrationContext(connection, self.database_file)
            self._create_latest_schema(context)
            SchemaVersion.ensure_metadata_tables(connection)
            SchemaVersion.write_version(connection, self.target_version)
            self._verify(connection, expected_version=self.target_version)
            connection.execute("COMMIT")
        except Exception as error:
            self._safe_rollback(connection)
            raise MigrationError(f"创建全新数据库结构失败：{error}") from error
        finally:
            connection.close()
        self._emit(
            progress_callback,
            MigrationProgress(
                stage="finish",
                step_index=steps,
                step_total=steps,
                from_version=None,
                to_version=self.target_version,
                message="数据库初始化完成",
            ),
        )
        loguru.logger.success(
            f"已创建全新数据库结构 v{self.target_version}：{self.database_file}"
        )
        return MigrationResult(
            status="created",
            previous_version=None,
            current_version=self.target_version,
            applied=(),
            backup_path=None,
            duration_ms=self._elapsed_ms(started_at),
        )

    def _migrate_existing(
        self,
        state: SchemaState,
        progress_callback: ProgressCallback | None,
        backup_provider: BackupProvider | None,
        started_at: float,
    ) -> MigrationResult:
        """备份后以单事务执行完整升级链路。"""
        chain: list[Migration] = self.registry.build_chain(
            state.current_version or 1, self.target_version
        )
        if not chain:
            return MigrationResult(
                status="up_to_date",
                previous_version=state.current_version,
                current_version=self.target_version,
                applied=(),
                backup_path=None,
                duration_ms=self._elapsed_ms(started_at),
            )

        backup_path = self._create_backup(backup_provider, progress_callback, state)
        applied: list[int] = []
        connection = self._open_connection()
        current_migration: Migration | None = None
        try:
            connection.execute("PRAGMA foreign_keys = OFF")
            connection.execute("BEGIN IMMEDIATE")
            context = MigrationContext(connection, self.database_file)
            SchemaVersion.ensure_metadata_tables(connection)
            if state.is_legacy:
                SchemaVersion.write_version(connection, 1)
                loguru.logger.info(
                    f"已校验旧版数据库结构，按 v1 基线纳入版本管理：{self.database_file}"
                )

            total_steps = len(chain)
            for index, migration in enumerate(chain):
                current_migration = migration
                self._emit(
                    progress_callback,
                    MigrationProgress(
                        stage="migrate",
                        step_index=index,
                        step_total=total_steps,
                        from_version=migration.from_version,
                        to_version=migration.to_version,
                        message=(
                            "正在执行升级 "
                            f"{index + 1}/{total_steps}：{migration.description}"
                        ),
                        backup_path=backup_path,
                    ),
                )
                step_started_at = time.perf_counter()
                migration.upgrade(context)
                step_duration_ms = self._elapsed_ms(step_started_at)
                SchemaVersion.write_version(connection, migration.to_version)
                SchemaVersion.append_history(
                    connection,
                    from_version=migration.from_version,
                    to_version=migration.to_version,
                    description=migration.description,
                    duration_ms=step_duration_ms,
                    backup_path=str(backup_path) if backup_path is not None else None,
                )
                applied.append(migration.to_version)

            self._emit(
                progress_callback,
                MigrationProgress(
                    stage="verify",
                    step_index=total_steps,
                    step_total=total_steps,
                    from_version=state.current_version,
                    to_version=self.target_version,
                    message="正在校验升级结果",
                    backup_path=backup_path,
                ),
            )
            self._verify(connection, expected_version=self.target_version)
            connection.execute("COMMIT")
        except MigrationError:
            self._safe_rollback(connection)
            raise
        except Exception as error:
            self._safe_rollback(connection)
            if current_migration is not None:
                loguru.logger.exception(
                    f"数据库结构升级失败：v{current_migration.from_version} → "
                    f"v{current_migration.to_version}"
                )
                raise MigrationStepError(
                    from_version=current_migration.from_version,
                    to_version=current_migration.to_version,
                    description=current_migration.description,
                    cause=error,
                ) from error
            raise MigrationError(f"数据库结构升级失败：{error}") from error
        finally:
            connection.close()

        self._emit(
            progress_callback,
            MigrationProgress(
                stage="finish",
                step_index=len(chain),
                step_total=len(chain),
                from_version=state.current_version,
                to_version=self.target_version,
                message="数据库结构升级完成",
                backup_path=backup_path,
            ),
        )
        loguru.logger.success(
            f"数据库结构已升级：v{state.current_version} → v{self.target_version}"
            f"（备份：{backup_path}）"
        )
        return MigrationResult(
            status="migrated",
            previous_version=state.current_version,
            current_version=self.target_version,
            applied=tuple(applied),
            backup_path=backup_path,
            duration_ms=self._elapsed_ms(started_at),
        )

    def _create_backup(
        self,
        backup_provider: BackupProvider | None,
        progress_callback: ProgressCallback | None,
        state: SchemaState,
    ) -> Path | None:
        """在执行迁移前创建升级前备份。"""
        self._emit(
            progress_callback,
            MigrationProgress(
                stage="backup",
                step_index=0,
                step_total=len(state.pending),
                from_version=state.current_version,
                to_version=self.target_version,
                message="正在备份当前数据库...",
            ),
        )
        if backup_provider is None:
            raise MigrationBackupError("缺少升级前备份提供者，已取消升级")
        try:
            backup_path = backup_provider.create_backup()
        except MigrationBackupError:
            raise
        except Exception as error:
            raise MigrationBackupError(f"升级前备份失败，已取消升级：{error}") from error
        self._emit(
            progress_callback,
            MigrationProgress(
                stage="backup",
                step_index=0,
                step_total=len(state.pending),
                from_version=state.current_version,
                to_version=self.target_version,
                message=f"升级前备份完成：{backup_path.name}",
                backup_path=backup_path,
            ),
        )
        return backup_path

    @staticmethod
    def _create_latest_schema(context: MigrationContext) -> None:
        """根据最新 ORM 实体生成当前目标版本的建表与建索引 SQL 并执行。"""
        from sqlalchemy.dialects import sqlite
        from sqlalchemy.schema import CreateIndex, CreateTable

        from src.common.database.entity.model import Base

        dialect = sqlite.dialect()
        for table in Base.metadata.sorted_tables:
            context.execute(str(CreateTable(table).compile(dialect=dialect)))
            for index in sorted(
                table.indexes, key=lambda each: each.name or ""
            ):
                context.execute(str(CreateIndex(index).compile(dialect=dialect)))

    def _open_connection(self) -> sqlite3.Connection:
        """打开执行迁移的专用 SQLite 连接。"""
        connection = sqlite3.connect(
            str(self.database_file), isolation_level=None, timeout=30
        )
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @staticmethod
    def _verify(connection: sqlite3.Connection, expected_version: int) -> None:
        """校验迁移后的外键、完整性与版本记录。

        Args:
            connection: 当前迁移连接。
            expected_version: 期望的结构版本。

        Raises:
            MigrationVerifyError: 任意校验项失败。
        """
        foreign_key_violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
        if foreign_key_violations:
            raise MigrationVerifyError(
                f"升级后外键检查失败，存在 {len(foreign_key_violations)} 条异常引用"
            )
        integrity_row = connection.execute("PRAGMA quick_check").fetchone()
        if integrity_row is None or integrity_row[0] != "ok":
            raise MigrationVerifyError(
                f"升级后完整性检查失败："
                f"{None if integrity_row is None else integrity_row[0]}"
            )
        actual_version = SchemaVersion.read_version(connection)
        if actual_version != expected_version:
            raise MigrationVerifyError(
                f"升级后版本记录不一致：期望 v{expected_version}，"
                f"实际 v{actual_version}"
            )

    @staticmethod
    def _safe_rollback(connection: sqlite3.Connection) -> None:
        """尽力回滚当前事务并记录回滚异常。"""
        if not connection.in_transaction:
            return
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error as error:
            loguru.logger.error(f"数据库迁移事务回滚失败：{error}")

    @staticmethod
    def _emit(
        callback: ProgressCallback | None, progress: MigrationProgress
    ) -> None:
        """触发进度回调。"""
        if callback is not None:
            callback(progress)

    @staticmethod
    def _elapsed_ms(started_at: float) -> int:
        """计算距起始时间的毫秒数。"""
        return int((time.perf_counter() - started_at) * 1000)
