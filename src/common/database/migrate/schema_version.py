"""数据库结构版本常量与元数据表读写。"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from src.core import __version__

CURRENT_SCHEMA_VERSION: int = 2
SCHEMA_VERSION_TABLE: str = "schema_version"
SCHEMA_HISTORY_TABLE: str = "schema_migration_history"

_SCHEMA_VERSION_TABLE_SQL: str = """
CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL CHECK (version >= 1),
    updated_at TEXT NOT NULL,
    app_version TEXT NOT NULL
)
"""

_SCHEMA_HISTORY_TABLE_SQL: str = """
CREATE TABLE IF NOT EXISTS schema_migration_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_version INTEGER NOT NULL,
    to_version INTEGER NOT NULL,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    app_version TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    backup_path TEXT
)
"""


class SchemaVersion:
    """维护数据库结构版本相关的元数据表。

    Attributes:
        CURRENT: 当前软件支持的数据库结构版本。
        VERSION_TABLE: 版本表名称。
        HISTORY_TABLE: 迁移历史表名称。
    """

    CURRENT: int = CURRENT_SCHEMA_VERSION
    VERSION_TABLE: str = SCHEMA_VERSION_TABLE
    HISTORY_TABLE: str = SCHEMA_HISTORY_TABLE

    @classmethod
    def ensure_metadata_tables(cls, connection: sqlite3.Connection) -> None:
        """在当前连接中确保版本表与迁移历史表存在。

        Args:
            connection: 已开启事务的 SQLite 连接。
        """
        connection.execute(_SCHEMA_VERSION_TABLE_SQL)
        connection.execute(_SCHEMA_HISTORY_TABLE_SQL)

    @classmethod
    def has_version_table(cls, connection: sqlite3.Connection) -> bool:
        """判断连接对应的数据库是否已有版本表。"""
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (SCHEMA_VERSION_TABLE,),
        ).fetchone()
        return row is not None

    @classmethod
    def read_version(cls, connection: sqlite3.Connection) -> int | None:
        """读取当前结构版本。

        Args:
            connection: SQLite 连接。

        Returns:
            当前版本号；版本表不存在或没有记录时返回 None。

        Raises:
            ValueError: 版本记录不是合法的正整数。
        """
        if not cls.has_version_table(connection):
            return None
        row = connection.execute(
            f"SELECT version FROM {SCHEMA_VERSION_TABLE} WHERE id = 1"
        ).fetchone()
        if row is None:
            return None
        version = row[0]
        if not isinstance(version, int) or version < 1:
            raise ValueError(f"数据库结构版本记录非法：{version!r}")
        return version

    @classmethod
    def write_version(
        cls,
        connection: sqlite3.Connection,
        version: int,
        app_version: str | None = None,
    ) -> None:
        """写入当前结构版本（单行 upsert）。

        Args:
            connection: 已开启事务的 SQLite 连接。
            version: 目标结构版本号。
            app_version: 软件版本号；默认为当前全局版本。
        """
        if version < 1:
            raise ValueError(f"数据库结构版本号必须为正整数：{version}")
        now = datetime.now().replace(microsecond=0).isoformat(sep=" ")
        connection.execute(
            f"""
            INSERT INTO {SCHEMA_VERSION_TABLE} (id, version, updated_at, app_version)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                version = excluded.version,
                updated_at = excluded.updated_at,
                app_version = excluded.app_version
            """,
            (version, now, app_version or __version__),
        )

    @classmethod
    def append_history(
        cls,
        connection: sqlite3.Connection,
        *,
        from_version: int,
        to_version: int,
        description: str,
        duration_ms: int,
        backup_path: str | None,
        app_version: str | None = None,
    ) -> None:
        """追加一条迁移历史记录。

        Args:
            connection: 已开启事务的 SQLite 连接。
            from_version: 起始结构版本。
            to_version: 目标结构版本。
            description: 迁移说明。
            duration_ms: 单步耗时（毫秒）。
            backup_path: 升级前备份路径文本。
            app_version: 软件版本号；默认为当前全局版本。
        """
        now = datetime.now().replace(microsecond=0).isoformat(sep=" ")
        connection.execute(
            f"""
            INSERT INTO {SCHEMA_HISTORY_TABLE} (
                from_version, to_version, description, applied_at,
                app_version, duration_ms, backup_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                from_version,
                to_version,
                description,
                now,
                app_version or __version__,
                duration_ms,
                backup_path,
            ),
        )
