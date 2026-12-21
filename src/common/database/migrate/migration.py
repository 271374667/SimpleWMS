"""单个数据库结构版本的迁移脚本基类。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from src.common.database.migrate.migration_context import MigrationContext


class Migration(ABC):
    """版本迁移脚本的抽象基类。

    Attributes:
        from_version: 起始结构版本号。
        to_version: 目标结构版本号，必须等于起始版本号加一。
        description: 迁移脚本的中文说明。
    """

    from_version: ClassVar[int]
    to_version: ClassVar[int]
    description: ClassVar[str]

    @abstractmethod
    def upgrade(self, context: MigrationContext) -> None:
        """在调用方开启的事务中执行本版本的结构升级。

        Args:
            context: 迁移 SQL 执行上下文。
        """
        raise NotImplementedError
