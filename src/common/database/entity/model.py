from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from src.common.database.utils.money import Money


class Base(DeclarativeBase):
    """所有 ORM 实体的声明式基类。"""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Batch(Base):
    """批次表：每次入库批次对应一条记录。"""

    __tablename__ = "batch"

    def __init__(self, **kw: object) -> None:
        super().__init__(**kw)

    # wave_serial_number 是批次号，每个批次号对应一个批次，批次号是唯一的
    # 比如2024年1月的第一批货物，批次号就是202401001
    # 后面的 001 是批次号的序号，每个批次号的序号都是从 001 开始递增的,最大为 999
    batch_serial_number: Mapped[str] = mapped_column(
        String(9), nullable=False, unique=True, index=True
    )
    batch_name: Mapped[str] = mapped_column(String(16), nullable=False)
    created_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, index=True
    )

    def __repr__(self) -> str:
        return (
            f"<Batch(batch_serial_number={self.batch_serial_number}, "
            f"batch_name={self.batch_name}, created_time={self.created_time})>"
        )


class Wave(Base):
    """波次表：每次出库波次对应一条记录。"""

    __tablename__ = "wave"

    # wave_number 是波次号，每个波次号对应一个波次，波次号是唯一的
    # 格式：年(4位) + 月(2位) + 日(2位) + 序号(3位)，共 11 位
    # 例：2024年1月1日的第一波货物，波次号为 20240101001
    # 序号当天从 001 起递增，最大为 999
    wave_serial_number: Mapped[str] = mapped_column(
        String(11), nullable=False, unique=True, index=True
    )
    wave_name: Mapped[str] = mapped_column(String(16), nullable=False)
    created_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, index=True
    )

    def __repr__(self) -> str:
        return (
            f"<Wave(wave_serial_number={self.wave_serial_number}, "
            f"wave_name={self.wave_name}, created_time={self.created_time})>"
        )


class Inventory(Base):
    """库存表：逐件商品记录。"""

    __tablename__ = "inventory"
    __table_args__ = (
        Index(
            "ix_inventory_item_brand_price_id",
            "item_name",
            "brand",
            "price_cents",
            "id",
        ),
        Index(
            "ix_inventory_batch_brand_item_sold_price",
            "batch_id",
            "brand",
            "item_name",
            "is_sold",
            "price_cents",
        ),
        Index(
            "ix_inventory_sold_item_brand_price",
            "is_sold",
            "item_name",
            "brand",
            "price_cents",
        ),
    )

    item_name: Mapped[str] = mapped_column(String(16), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    brand: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    is_sold: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, index=True
    )
    return_times: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("batch.id"), nullable=False, index=True
    )
    wave_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("wave.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, index=True
    )
    created_by: Mapped[str] = mapped_column(
        String(32), nullable=False, default="", server_default=""
    )

    # 使用 backref 参数可以在 Batch 类中通过 batch.inventory 访问到 Inventory 类
    batch: Mapped[Batch] = relationship(
        "Batch",
        backref="inventory",
        cascade="all, delete-orphan",
        single_parent=True,
    )
    wave: Mapped[Wave] = relationship("Wave", backref="inventory")

    @property
    def price(self) -> float:
        """以元为单位的商品价格（由 price_cents 精确换算）。"""
        return Money.from_cents(self.price_cents)

    @price.setter
    def price(self, value: float | int | str | Decimal) -> None:
        """接收元金额并转换为整数分写入 price_cents。"""
        self.price_cents = Money.to_cents(value)

    def __repr__(self) -> str:
        return (
            f"<Inventory(item_name={self.item_name}, price={self.price}, "
            f"brand={self.brand}, return_times={self.return_times}, "
            f"created_at={self.created_at}, created_by={self.created_by}, "
            f"batch={self.batch}, wave={self.wave})>"
        )
