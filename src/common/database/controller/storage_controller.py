from dataclasses import dataclass
from datetime import datetime
from typing import List, Tuple

from src.common.database.entity import model
from src.common.database.query_filter import IdFilter
from src.common.database.service.add_model_service import AddModelService
from src.common.database.service.get_attribute_service import GetAttributeService
from src.common.database.service.get_model_service import GetModelService
from src.common.database.service.set_model_service import SetModelService
from src.common.database.utils import convert
from src.core.value_object import ReturnFailure


@dataclass(order=True)
class StorageData:
    item_id: int
    item_name: str
    brand: str
    price: float
    batch_name: str
    batch_serial_number: str
    created_time: datetime


class StorageController:
    def __init__(self):
        self._add_model_service = AddModelService()
        self._get_attribute_service = GetAttributeService()
        self._get_model_service = GetModelService()
        self._set_model_service = SetModelService()

    def get_inventory_by_ean13(self, ean13: str) -> model.Inventory:
        """根据EAN13获取库存信息"""
        query = self._get_model_service.get_all_inventory()
        query = IdFilter.inventory_ean13(query, ean13)
        return query.first()

    def export_to_database(
        self,
        data: List[Tuple[str, str, float, str]],
        operator: str = "系统",
    ) -> None:
        """在单个事务中批量写入入库数据。

        Args:
            data: 每行格式为 ``(商品名称, 品牌, 价格, 批次序号)``。
            operator: 本次入库的操作人名称。
        """
        rows: list[tuple[str, str, float, str, str]] = []
        for item_name, brand, price, batch_serial_number in data:
            batch_name = (
                convert.BatchConverter.convert_batch_serial_number_to_batch_name(
                    batch_serial_number
                )
            )
            rows.append(
                (item_name, brand, float(price), batch_serial_number, batch_name)
            )
        self._add_model_service.add_inventory_batch(rows, operator=operator)

    def get_latest_batch_serial_number(self) -> str:
        """计算当前应使用的批次序号，不创建批次记录。"""
        return self._get_attribute_service.get_latest_batch_serial_number()

    def get_recent_product_suggestions(
        self, limit: int = 200
    ) -> list[tuple[str, str, float]]:
        """获取历史商品联想数据（名称、品牌、价格）。"""
        return self._get_attribute_service.get_recent_product_suggestions(limit=limit)

    def get_all_inventory_and_batch_greater_than_id(self, id: int) -> List[StorageData]:
        """获取所有的库存信息

        返回值不仅仅是库存信息，还包括了批次信息
        返回的数据格式为一个InventoryAndBatchInfo内容如下：
            [名称，品牌，价格，批次名称，批次序号，批次创建时间]
        """
        query = self._get_model_service.get_all_inventory()
        query = IdFilter.inventory_id_greater_than(query, id)
        inventory_list = query.all()
        result = [
            StorageData(
                item_id=inventory.id,
                item_name=inventory.item_name,
                brand=inventory.brand,
                price=inventory.price,
                batch_name=inventory.batch.batch_name,
                batch_serial_number=inventory.batch.batch_serial_number,
                created_time=inventory.batch.created_time,
            )
            for inventory in inventory_list
        ]
        # 按照 id 字段排序
        result = sorted(result, key=lambda x: x.item_id)
        return result

    def get_latest_inventory_id(self) -> int:
        """获取最新的库存ID"""
        return self._get_attribute_service.get_inventory_latest_id()

    def is_real_ean13(self, ean13: str) -> bool:
        """检测是否是真实的EAN13"""
        really_ean13 = convert.EAN13Converter.convert_id_to_ean13(int(ean13[:12]))
        return really_ean13 == ean13

    def is_inventory_sold(self, ean13: str) -> bool:
        """检测库存是否已经出库"""
        query = self._get_model_service.get_all_inventory()
        query = IdFilter.inventory_ean13(query, ean13)
        result = query.first()
        return False if result is None else result.is_sold != 0

    def set_inventory_return_times_and_is_sold(self, ean13: str) -> None:
        """设置库存的退货次数和是否出库"""
        self._set_model_service.set_inventory_return_and_sold(ean13)

    def set_inventories_return_times_and_is_sold(
        self, ean13s: list[str]
    ) -> list[ReturnFailure]:
        """整批校验并在单个事务中批量设置库存的退货次数和是否出库。

        Args:
            ean13s: 需要退货的商品 EAN13 列表。

        Returns:
            未通过校验的记录清单；为空表示已全部通过并提交。
        """
        return self._set_model_service.set_inventories_return_and_sold(ean13s)

    def _is_batch_today(self, serial_number: str) -> bool:
        """判断这个批次是否是今天的"""
        today = datetime.now()

        query = self._get_model_service.get_all_batch()
        query = IdFilter.batch_serial_number(query, serial_number)
        batch_sqalchemy_model = query.first()
        if not batch_sqalchemy_model:
            return True
        batch_time = batch_sqalchemy_model.created_time
        return (
            batch_time.year == today.year
            and batch_time.month == today.month
            and batch_time.day == today.day
        )


if __name__ == "__main__":
    s = StorageController()
    a = ["202401001", "202401002", "202401001"]
    # print(SType.get_latest_batch_serial_number())
