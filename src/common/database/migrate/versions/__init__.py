"""显式登记所有数据库结构版本迁移脚本。"""

from __future__ import annotations

from src.common.database.migrate.migration import Migration
from src.common.database.migrate.registry import MigrationRegistry
from src.common.database.migrate.versions.v0002_inventory_audit_money import (
    V0002InventoryAuditMoney,
)

MIGRATION_CLASSES: tuple[type[Migration], ...] = (V0002InventoryAuditMoney,)


class MigrationVersions:
    """汇总版本迁移脚本并构建注册表。"""

    @staticmethod
    def build_registry() -> MigrationRegistry:
        """创建包含项目全部已发布迁移脚本的注册表。"""
        return MigrationRegistry(MIGRATION_CLASSES)
