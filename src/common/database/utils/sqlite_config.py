"""SQLite 引擎连接参数配置（WAL 与忙等待超时）。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, event


class SqliteConfig:
    """为 SQLite 连接统一设置 WAL、同步级别与忙等待超时。

    Attributes:
        BUSY_TIMEOUT_MS: 数据库被占用时的忙等待超时（毫秒）。
    """

    BUSY_TIMEOUT_MS: int = 30000

    @classmethod
    def configure_engine(cls, engine: Engine) -> None:
        """在 SQLAlchemy 引擎建立每个连接时应用 SQLite PRAGMA。

        Args:
            engine: 待配置的 SQLAlchemy 引擎。
        """
        event.listen(engine, "connect", cls._apply_connection_pragmas)

    @classmethod
    def _apply_connection_pragmas(
        cls, dbapi_connection: Any, _connection_record: object
    ) -> None:
        """在连接建立时执行 PRAGMA 设置。

        Args:
            dbapi_connection: SQLite 原生 DBAPI 连接。
            _connection_record: SQLAlchemy 连接记录（未使用）。
        """
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f"PRAGMA busy_timeout = {cls.BUSY_TIMEOUT_MS}")
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.execute("PRAGMA synchronous = NORMAL")
        finally:
            cursor.close()
