"""迁移脚本注册表与版本链路构建。"""

from __future__ import annotations

from collections.abc import Iterable

from src.common.database.migrate.errors import MigrationChainGapError
from src.common.database.migrate.migration import Migration
from src.common.database.migrate.types import PendingStep


class MigrationRegistry:
    """按起始版本登记迁移脚本并构建有序升级链路。

    Attributes:
        _migrations: 起始版本号到迁移脚本类的映射。
    """

    def __init__(self, migrations: Iterable[type[Migration]] = ()) -> None:
        self._migrations: dict[int, type[Migration]] = {}
        for migration_cls in migrations:
            self.register(migration_cls)

    def register(self, migration_cls: type[Migration]) -> None:
        """登记一个迁移脚本类。

        Args:
            migration_cls: 迁移脚本类。

        Raises:
            MigrationChainGapError: 起始版本重复或版本号关系不合法。
        """
        if migration_cls.from_version < 1:
            raise MigrationChainGapError(
                f"迁移脚本起始版本必须 >= 1：{migration_cls.__name__}"
            )
        if migration_cls.to_version != migration_cls.from_version + 1:
            raise MigrationChainGapError(
                f"迁移脚本必须只升级一个版本：{migration_cls.__name__} "
                f"v{migration_cls.from_version} → v{migration_cls.to_version}"
            )
        if migration_cls.from_version in self._migrations:
            raise MigrationChainGapError(
                f"起始版本 v{migration_cls.from_version} 存在重复迁移脚本"
            )
        self._migrations[migration_cls.from_version] = migration_cls

    def validate(self, target_version: int) -> None:
        """校验注册表覆盖从 v1 到目标版本的每一级升级。

        Args:
            target_version: 目标结构版本。

        Raises:
            MigrationChainGapError: 存在缺口、越界版本或重复版本。
        """
        if target_version < 1:
            raise MigrationChainGapError(f"目标结构版本非法：{target_version}")
        for from_version, migration_cls in self._migrations.items():
            if migration_cls.to_version > target_version:
                raise MigrationChainGapError(
                    f"存在超出目标版本 v{target_version} 的迁移脚本："
                    f"{migration_cls.__name__}"
                )
        for version in range(1, target_version):
            if version not in self._migrations:
                raise MigrationChainGapError(
                    f"缺少 v{version} → v{version + 1} 的迁移脚本"
                )

    def build_chain(
        self, current_version: int, target_version: int
    ) -> list[Migration]:
        """构建从当前版本升级到目标版本的迁移实例列表。

        Args:
            current_version: 当前结构版本。
            target_version: 目标结构版本。

        Returns:
            按版本升序排列的迁移脚本实例列表。

        Raises:
            MigrationChainGapError: 当前版本高于目标版本或链路不完整。
        """
        if current_version > target_version:
            raise MigrationChainGapError(
                f"当前结构版本 v{current_version} 高于目标版本 v{target_version}"
            )
        self.validate(target_version)
        chain: list[Migration] = []
        for version in range(current_version, target_version):
            migration_cls = self._migrations.get(version)
            if migration_cls is None:
                raise MigrationChainGapError(
                    f"缺少 v{version} → v{version + 1} 的迁移脚本"
                )
            chain.append(migration_cls())
        return chain

    def list_pending(
        self, current_version: int, target_version: int
    ) -> tuple[PendingStep, ...]:
        """生成待执行步骤的信息元组。

        Args:
            current_version: 当前结构版本。
            target_version: 目标结构版本。

        Returns:
            待执行步骤信息元组。
        """
        return tuple(
            PendingStep(
                from_version=migration.from_version,
                to_version=migration.to_version,
                description=migration.description,
            )
            for migration in self.build_chain(current_version, target_version)
        )
