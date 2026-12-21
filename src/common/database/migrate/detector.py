"""数据库结构版本检测与旧库基线校验。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.common.database.migrate.errors import LegacySchemaError, SchemaTooNewError
from src.common.database.migrate.registry import MigrationRegistry
from src.common.database.migrate.schema_version import SchemaVersion
from src.common.database.migrate.types import SchemaState

_BUSINESS_TABLES: tuple[str, ...] = ("batch", "wave", "inventory")
_V1_REQUIRED_COLUMNS: dict[str, frozenset[str]] = {
    "batch": frozenset(
        {"id", "is_active", "batch_serial_number", "batch_name", "created_time"}
    ),
    "wave": frozenset(
        {"id", "is_active", "wave_serial_number", "wave_name", "created_time"}
    ),
    "inventory": frozenset(
        {
            "id",
            "is_active",
            "item_name",
            "price",
            "brand",
            "is_sold",
            "return_times",
            "batch_id",
            "wave_id",
        }
    ),
}


class SchemaDetector:
    """检查数据库文件状态并计算待迁移步骤。

    Attributes:
        database_file: 目标数据库文件路径。
        registry: 迁移脚本注册表。
        target_version: 软件支持的目标结构版本。
    """

    def __init__(
        self,
        database_file: Path,
        registry: MigrationRegistry,
        target_version: int,
    ) -> None:
        self.database_file = database_file
        self.registry = registry
        self.target_version = target_version

    def detect(self) -> SchemaState:
        """检测数据库当前结构版本与待迁移步骤。

        Returns:
            数据库结构状态。

        Raises:
            SchemaTooNewError: 数据库版本高于软件支持的目标版本。
            LegacySchemaError: 旧库结构校验失败或元数据异常。
        """
        if not self.database_file.exists():
            return SchemaState(
                database_file=self.database_file,
                exists=False,
                has_business_tables=False,
                is_legacy=False,
                current_version=None,
                target_version=self.target_version,
                pending=(),
            )

        connection = sqlite3.connect(str(self.database_file), timeout=30)
        try:
            connection.execute("PRAGMA busy_timeout = 30000")
            existing_tables = self._existing_tables(connection)
            business_tables = {
                name for name in _BUSINESS_TABLES if name in existing_tables
            }
            if not business_tables:
                return SchemaState(
                    database_file=self.database_file,
                    exists=True,
                    has_business_tables=False,
                    is_legacy=False,
                    current_version=None,
                    target_version=self.target_version,
                    pending=(),
                )
            if business_tables != set(_BUSINESS_TABLES):
                missing = sorted(set(_BUSINESS_TABLES) - business_tables)
                raise LegacySchemaError(
                    f"数据库缺少必要的业务表：{'、'.join(missing)}"
                )

            if SchemaVersion.has_version_table(connection):
                try:
                    current_version = SchemaVersion.read_version(connection)
                except ValueError as error:
                    raise LegacySchemaError(str(error)) from error
                if current_version is None:
                    raise LegacySchemaError("schema_version 表存在但没有版本记录")
                if current_version > self.target_version:
                    raise SchemaTooNewError(
                        f"数据库由更新版本的软件创建（结构版本 v{current_version}），"
                        f"当前软件仅支持到 v{self.target_version}，请先更新软件，"
                        "不要降级使用。"
                    )
                pending = self.registry.list_pending(
                    current_version, self.target_version
                )
                return SchemaState(
                    database_file=self.database_file,
                    exists=True,
                    has_business_tables=True,
                    is_legacy=False,
                    current_version=current_version,
                    target_version=self.target_version,
                    pending=pending,
                )

            self._validate_legacy_columns(connection)
            pending = self.registry.list_pending(1, self.target_version)
            return SchemaState(
                database_file=self.database_file,
                exists=True,
                has_business_tables=True,
                is_legacy=True,
                current_version=1,
                target_version=self.target_version,
                pending=pending,
            )
        finally:
            connection.close()

    @staticmethod
    def _existing_tables(connection: sqlite3.Connection) -> set[str]:
        """返回数据库内全部表名。"""
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        return {str(row[0]) for row in rows}

    def _validate_legacy_columns(self, connection: sqlite3.Connection) -> None:
        """校验无版本旧库是否符合 v1 基线表结构。

        Args:
            connection: 已打开的 SQLite 连接。

        Raises:
            LegacySchemaError: 任意业务表缺少 v1 基线列。
        """
        for table_name, required_columns in _V1_REQUIRED_COLUMNS.items():
            rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
            actual_columns = {str(row[1]) for row in rows}
            missing = sorted(required_columns - actual_columns)
            if missing:
                raise LegacySchemaError(
                    f"旧版数据库表 {table_name} 缺少必要字段：{'、'.join(missing)}"
                )
