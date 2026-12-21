"""WMS 数据类,负责存储 WMS 模块的数据类.

因为需要在表格里面显示表头,所以字段都是中文
"""

from abc import ABC
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from src.core.enums import (
    AccountPermissionEnum,
    BasicSearchCombboxOperationEnum,
)


class DataclassBase(ABC):
    pass


@dataclass(slots=True, frozen=True)
class BasicSearchDataclass(DataclassBase):
    """基本查询"""

    Ean13码: str
    商品名称: str
    品牌名称: str
    价格: float
    批次编号: str
    入库时间: datetime
    入库天数: int
    退货次数: int
    是否售出: bool
    波次编号: Optional[str] = "无波次"
    出库时间: Optional[datetime] = None
    操作人: str = ""


@dataclass(slots=True, frozen=True)
class BasicSearchParameterDataclass(DataclassBase):
    """基本查询参数"""

    ean13: Optional[str] = None
    name: Optional[str] = None
    brand: Optional[str] = None
    has_price: Optional[bool] = None
    price: Optional[float] = None
    price_operation: Optional[BasicSearchCombboxOperationEnum] = None
    batch_serial_number: Optional[str] = None
    wave_serial_number: Optional[str] = None
    has_storage_days: Optional[bool] = None
    storage_days: Optional[int] = None
    storage_days_operation: Optional[BasicSearchCombboxOperationEnum] = None
    hide_sold_item: Optional[bool] = None
    hide_has_return_item: Optional[bool] = None
    sort_by: Optional[str] = None
    sort_order: Optional[str] = None
    has_sort: Optional[bool] = None


@dataclass(slots=True, frozen=True)
class GroupSummaryDataclass(DataclassBase):
    """分级查看第一级的品牌与产品名称公共字段。"""

    品牌名称: str
    产品名称: str


@dataclass(slots=True, frozen=True)
class InventorySummaryDataclass(GroupSummaryDataclass):
    """库存汇总第一级：按品牌与产品名称汇总库存数量。"""

    总件数: int
    在库件数: int
    已售件数: int


@dataclass(slots=True, frozen=True)
class InventoryBatchSummaryDataclass(DataclassBase):
    """库存汇总第二级：按批次归类的 EAN13 连续区间。"""

    批次编号: str
    入库日期: date
    起始EAN13: str
    结束EAN13: str
    件数: int
    在库件数: int
    已售件数: int


@dataclass(slots=True, frozen=True)
class InventoryWaveSummaryDataclass(DataclassBase):
    """库存汇总第二级：按波次归类的 EAN13 连续区间。"""

    波次编号: str
    出库日期: Optional[date]
    起始EAN13: str
    结束EAN13: str
    件数: int
    在库件数: int
    已售件数: int


@dataclass(slots=True, frozen=True)
class UnsalableDataclass(DataclassBase):
    """滞销"""

    商品名称: str
    品牌名称: str
    批次编号: str
    入库天数: int
    库存量: int
    总数: int
    存货率: float


@dataclass(slots=True, frozen=True)
class UnsalableSummaryDataclass(GroupSummaryDataclass):
    """滞销商品第一级：按品牌与产品名称汇总。"""

    批次数: int
    滞销件数: int
    总数: int


@dataclass(slots=True, frozen=True)
class UnsalableDetailDataclass(DataclassBase):
    """滞销商品第二级：批次指标与 EAN13 连续区间。"""

    批次编号: str
    入库日期: date
    入库天数: int
    库存量: int
    总数: int
    存货率: float
    起始EAN13: str
    结束EAN13: str
    件数: int


@dataclass(slots=True, frozen=True)
class OutOfStockDataclass(DataclassBase):
    """脱销"""

    商品名称: str
    品牌名称: str
    批次编号: str
    入库天数: int
    库存量: int
    总数: int
    存货率: float


@dataclass(slots=True, frozen=True)
class OutOfStockSummaryDataclass(GroupSummaryDataclass):
    """脱销商品第一级：按品牌与产品名称汇总。"""

    批次数: int
    脱销件数: int
    总数: int


@dataclass(slots=True, frozen=True)
class OutOfStockDetailDataclass(DataclassBase):
    """脱销商品第二级：批次指标与 EAN13 连续区间。"""

    批次编号: str
    入库日期: date
    入库天数: int
    库存量: int
    总数: int
    存货率: float
    起始EAN13: str
    结束EAN13: str
    件数: int


@dataclass(slots=True, frozen=True)
class ReturnTimesDataclass(DataclassBase):
    """退货次数"""

    商品名称: str
    品牌名称: str
    批次编号: str
    入库时间: datetime
    退货次数: int
    Ean13码: str


@dataclass(slots=True, frozen=True)
class ReturnTimesSummaryDataclass(GroupSummaryDataclass):
    """查看退货第一级：按品牌与产品名称汇总。"""

    退货件数: int
    累计退货次数: int


@dataclass(slots=True, frozen=True)
class ReturnTimesDetailDataclass(DataclassBase):
    """查看退货第二级：批次与 EAN13 连续区间。"""

    批次编号: str
    入库日期: date
    起始EAN13: str
    结束EAN13: str
    件数: int
    退货次数合计: int


@dataclass(slots=True, frozen=True)
class Ean13RangeItemDataclass(DataclassBase):
    """EAN13 区间展开后的逐件库存明细。"""

    EAN13码: str
    产品名称: str
    品牌名称: str
    批次编号: str
    波次编号: str
    入库日期: date
    是否售出: bool
    退货次数: int
    价格: float


@dataclass(frozen=True, slots=True)
class Account:
    username: str = ""
    password: str = ""
    permissions: AccountPermissionEnum = AccountPermissionEnum.Viewer

    def to_dict(self):
        return {
            "username": self.username,
            "password": self.password,
            "permissions": self.permissions.value,
        }

    @classmethod
    def from_dict(cls, account_dict):
        return cls(**account_dict)
