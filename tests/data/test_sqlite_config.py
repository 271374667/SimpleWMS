"""SQLite 引擎连接参数测试。"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, text

from src.common.database.utils.sqlite_config import SqliteConfig


class TestSqliteConfig:
    def test_configure_engine_enables_wal_and_busy_timeout(self, tmp_path: Path):
        engine = create_engine(
            f"sqlite+pysqlite:///{tmp_path / 'wal.db'}",
            connect_args={"timeout": 30},
        )
        SqliteConfig.configure_engine(engine)
        try:
            with engine.connect() as connection:
                assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"
                assert (
                    connection.execute(text("PRAGMA busy_timeout")).scalar()
                    == SqliteConfig.BUSY_TIMEOUT_MS
                )
                assert connection.execute(text("PRAGMA synchronous")).scalar() == 1
        finally:
            engine.dispose()
