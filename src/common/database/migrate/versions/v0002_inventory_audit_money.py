"""v1 → v2：金额分存储、逐件入库时间/操作人字段与常用查询索引。"""

from __future__ import annotations

from typing import ClassVar

from src.common.database.migrate.migration import Migration
from src.common.database.migrate.migration_context import MigrationContext


class V0002InventoryAuditMoney(Migration):
    """把库存表升级为金额分存储并补充逐件时间、操作人与查询索引。

    Attributes:
        from_version: 起始结构版本。
        to_version: 目标结构版本。
        description: 迁移说明。
    """

    from_version: ClassVar[int] = 1
    to_version: ClassVar[int] = 2
    description: ClassVar[str] = (
        "库存表改为金额分存储（price_cents），新增逐件入库时间（created_at）"
        "与操作人（created_by），并补充常用查询索引"
    )

    def upgrade(self, context: MigrationContext) -> None:
        """重建 inventory 表并回填历史数据。

        Args:
            context: 迁移 SQL 执行上下文。
        """
        context.rebuild_table(
            "inventory",
            create_table_sql="""
                CREATE TABLE inventory__new (
                    id INTEGER NOT NULL,
                    is_active INTEGER NOT NULL,
                    item_name VARCHAR(16) NOT NULL,
                    price_cents INTEGER NOT NULL,
                    brand VARCHAR(16) NOT NULL,
                    is_sold INTEGER NOT NULL,
                    return_times INTEGER NOT NULL,
                    batch_id INTEGER NOT NULL,
                    wave_id INTEGER,
                    created_at DATETIME NOT NULL,
                    created_by VARCHAR(32) NOT NULL,
                    PRIMARY KEY (id),
                    FOREIGN KEY(batch_id) REFERENCES batch (id),
                    FOREIGN KEY(wave_id) REFERENCES wave (id)
                )
            """,
            copy_sql="""
                INSERT INTO inventory__new (
                    id, is_active, item_name, price_cents, brand, is_sold,
                    return_times, batch_id, wave_id, created_at, created_by
                )
                SELECT
                    i.id,
                    i.is_active,
                    i.item_name,
                    CAST(ROUND(i.price * 100) AS INTEGER),
                    i.brand,
                    i.is_sold,
                    i.return_times,
                    i.batch_id,
                    i.wave_id,
                    COALESCE(b.created_time, CURRENT_TIMESTAMP),
                    '历史数据'
                FROM inventory AS i
                LEFT JOIN batch AS b ON b.id = i.batch_id
            """,
            post_sql=(
                "CREATE INDEX ix_inventory_brand ON inventory (brand)",
                "CREATE INDEX ix_inventory_is_sold ON inventory (is_sold)",
                "CREATE INDEX ix_inventory_return_times ON inventory (return_times)",
                "CREATE INDEX ix_inventory_batch_id ON inventory (batch_id)",
                "CREATE INDEX ix_inventory_wave_id ON inventory (wave_id)",
                "CREATE INDEX ix_inventory_created_at ON inventory (created_at)",
                "CREATE INDEX ix_inventory_item_brand_price_id "
                "ON inventory (item_name, brand, price_cents, id)",
                "CREATE INDEX ix_inventory_batch_brand_item_sold_price "
                "ON inventory (batch_id, brand, item_name, is_sold, price_cents)",
                "CREATE INDEX ix_inventory_sold_item_brand_price "
                "ON inventory (is_sold, item_name, brand, price_cents)",
                "CREATE INDEX ix_batch_created_time ON batch (created_time)",
                "CREATE INDEX ix_wave_created_time ON wave (created_time)",
                "ANALYZE",
            ),
        )
