"""迁移脚本可用的 SQLite 执行上下文。"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path


class MigrationContext:
    """封装迁移脚本使用的 SQLite 连接与常用结构查询。

    Attributes:
        connection: 当前迁移事务使用的 SQLite 连接。
        database_file: 被迁移的数据库文件路径。
    """

    def __init__(self, connection: sqlite3.Connection, database_file: Path) -> None:
        self.connection = connection
        self.database_file = database_file

    def execute(
        self, sql: str, params: Sequence[object] | None = None
    ) -> sqlite3.Cursor:
        """执行一条 SQL 并返回游标。

        Args:
            sql: 待执行的 SQL 语句。
            params: SQL 参数序列。

        Returns:
            SQLite 游标。
        """
        if params is None:
            return self.connection.execute(sql)
        return self.connection.execute(sql, params)

    def executemany(
        self, sql: str, params_list: Sequence[Sequence[object]]
    ) -> sqlite3.Cursor:
        """批量执行同一条 SQL。

        Args:
            sql: 待执行的 SQL 语句。
            params_list: 参数序列的列表。

        Returns:
            SQLite 游标。
        """
        return self.connection.executemany(sql, params_list)

    def scalar(
        self, sql: str, params: Sequence[object] | None = None
    ) -> object | None:
        """查询单个标量值。

        Args:
            sql: 查询 SQL。
            params: 查询参数。

        Returns:
            第一行第一列的值；没有结果时返回 None。
        """
        row = self.execute(sql, params).fetchone()
        return None if row is None else row[0]

    def query(
        self, sql: str, params: Sequence[object] | None = None
    ) -> list[tuple[object, ...]]:
        """查询多行结果。

        Args:
            sql: 查询 SQL。
            params: 查询参数。

        Returns:
            查询到的行列表。
        """
        return [tuple(row) for row in self.execute(sql, params).fetchall()]

    def table_exists(self, table_name: str) -> bool:
        """判断表是否存在。

        Args:
            table_name: 表名。

        Returns:
            表存在时为 True。
        """
        row = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        return row is not None

    def table_columns(self, table_name: str) -> list[str]:
        """读取表的列名列表。

        Args:
            table_name: 表名。

        Returns:
            按表结构顺序排列的列名列表。
        """
        rows = self.connection.execute(f"PRAGMA table_info({table_name})").fetchall()
        return [str(row[1]) for row in rows]

    def index_names(self, table_name: str) -> list[str]:
        """读取表上的索引名称列表（不含自动索引）。

        Args:
            table_name: 表名。

        Returns:
            索引名称列表。
        """
        rows = self.connection.execute(f"PRAGMA index_list({table_name})").fetchall()
        return [str(row[1]) for row in rows if not str(row[1]).startswith("sqlite_autoindex")]

    def rebuild_table(
        self,
        table_name: str,
        *,
        create_table_sql: str,
        copy_sql: str,
        post_sql: Sequence[str] = (),
    ) -> None:
        """按 SQLite 官方推荐流程重建表。

        Note:
            调用方需在迁移脚本中传入以 ``*_new`` 命名的建表 SQL 与数据拷贝 SQL，
            本方法负责备份表替换顺序：建新表 → 拷数据 → 删旧表 → 改名 → 重建索引/触发器。

        Args:
            table_name: 被重建的原表名。
            create_table_sql: 创建临时新表的 SQL，新表名由调用方自行约定。
            copy_sql: 从旧表拷贝数据到新表的 SQL。
            post_sql: 改名之后需要执行的索引/触发器重建语句。
        """
        new_table_name = f"{table_name}__new"
        if new_table_name not in create_table_sql:
            raise ValueError("重建表的建表 SQL 必须创建约定名称的临时表")
        self.execute(create_table_sql)
        self.execute(copy_sql)
        self.execute(f"DROP TABLE {table_name}")
        self.execute(f"ALTER TABLE {new_table_name} RENAME TO {table_name}")
        for statement in post_sql:
            self.execute(statement)
