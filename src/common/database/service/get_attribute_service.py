from datetime import date
from datetime import datetime
from typing import Optional, Tuple

from sqlalchemy import case, func

from src.common.database import Session
from src.common.database.entity import model
from src.common.database.query_filter import TimeFilter, TimeFilterEnum
from src.common.database.service.get_model_service import GetModelService
from src.common.database.utils import serial_number
from src.common.database.utils.money import Money
from src.common.database.utils.serial_number import BatchSerialNumberLimitError


class GetAttributeService:
    def __init__(self):
        self._session = Session
        self._get_model_service = GetModelService()

    # 返回 id
    def get_batch_latest_id(self) -> int:
        batch = self._session.query(model.Batch).order_by(model.Batch.id.desc()).first()
        return 0 if batch is None else batch.id

    def get_wave_latest_id(self) -> int:
        wave = self._session.query(model.Wave).order_by(model.Wave.id.desc()).first()
        return 0 if wave is None else wave.id

    def get_inventory_latest_id(self) -> int:
        inventory = (
            self._session.query(model.Inventory)
            .order_by(model.Inventory.id.desc())
            .first()
        )
        return 0 if inventory is None else inventory.id

    # 返回 serial_number
    def get_all_batch_serial_number_this_month(self) -> list[str]:
        query = self._get_model_service.get_all_batch()
        query = TimeFilter.batch_created_time(
            query, time_filter_enum=TimeFilterEnum.Month
        )
        batch_sqlalchemy_model = query.all()
        return [x.batch_serial_number for x in batch_sqlalchemy_model]

    def get_all_wave_serial_number_this_month(self) -> list[str]:
        query = self._get_model_service.get_all_wave()
        query = TimeFilter.wave_created_time(
            query, time_filter_enum=TimeFilterEnum.Month
        )
        wave_sqlalchemy_model = query.all()
        return [x.wave_serial_number for x in wave_sqlalchemy_model]

    def get_latest_batch_serial_number(self) -> str:
        """计算当前应使用的批次序号，不创建批次记录。"""
        today = date.today()
        year = today.year
        month = today.month

        # 如果本月没有任何批次，返回本月第一个批次号
        batchs_this_month = self.get_all_batch_serial_number_this_month()
        if not batchs_this_month:
            return f"{year}{month:02d}001"

        latest_batch_query = self._get_model_service.get_all_batch().order_by(
            model.Batch.id.desc()
        )
        latest_batch = latest_batch_query.first()
        if latest_batch is None:
            return f"{year}{month:02d}001"

        # 只有年月日都相同才复用最新批次号
        latest_time = latest_batch.created_time
        if (
            latest_time.year == today.year
            and latest_time.month == today.month
            and latest_time.day == today.day
        ):
            return latest_batch.batch_serial_number

        # 否则在上一个批次序号基础上 +1，达到 999 上限时直接报错
        lastest_batch_int = serial_number.parser_serial_number_to_int(
            latest_batch.batch_serial_number
        )
        if lastest_batch_int >= 999:
            raise BatchSerialNumberLimitError(
                "当前批次序号已达到 999 上限，不支持继续创建新批次"
            )
        return f"{year}{month:02d}{lastest_batch_int + 1:03d}"

    def get_latest_persisted_batch_serial_number(self) -> Optional[str]:
        """获取数据库中实际存在的最新批次序号，不创建任何记录。"""
        latest_batch = (
            self._get_model_service.get_all_batch()
            .order_by(model.Batch.id.desc())
            .first()
        )
        return None if latest_batch is None else latest_batch.batch_serial_number

    def get_latest_wave_serial_number(self) -> str:
        """计算当前应使用的波次序号，不创建波次记录。"""
        today = date.today()
        year = today.year
        month = today.month
        day = today.day

        latest_wave = (
            self._get_model_service.get_all_wave()
            .order_by(model.Wave.id.desc())
            .first()
        )

        if latest_wave is not None:
            lt = latest_wave.created_time
            if lt.year == year and lt.month == month and lt.day == day:
                return latest_wave.wave_serial_number

        # 今天尚无波次或暂无任何波次时，从 001 开始
        return f"{year}{month:02d}{day:02d}001"

    def get_recent_product_suggestions(
        self, limit: int = 200
    ) -> list[tuple[str, str, float]]:
        """按最近入库顺序获取历史商品（名称、品牌、价格）用于输入联想。

        Args:
            limit: 最多返回多少组不同的商品。

        Returns:
            去重后的 ``(商品名称, 品牌, 价格)`` 列表，最近使用过的排在前。
        """
        rows = (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Inventory.price_cents,
                func.max(model.Inventory.id).label("latest_id"),
            )
            .group_by(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Inventory.price_cents,
            )
            .order_by(func.max(model.Inventory.id).desc())
            .limit(limit)
            .all()
        )
        return [
            (
                str(item_name),
                str(brand),
                Money.from_cents(int(price_cents)),
            )
            for item_name, brand, price_cents, _latest_id in rows
        ]

    @staticmethod
    def _group_time_expression(use_item_time: bool):
        """返回分组统计使用的入库时间列表达式。"""
        if use_item_time:
            return func.min(model.Inventory.created_at)
        return model.Batch.created_time

    def get_sale_summary_group_by_batch_brand_name(
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        use_item_time: bool = False,
    ) -> list[tuple[str, str, str, datetime, int, int]]:
        """一次 SQL 汇总每个（批次、品牌、商品）分组的销售与库存数量。

        Returns:
            每行 ``(商品名称, 品牌, 批次号, 入库时间, 总数, 未售出库存量)``，
            仅返回至少有一件未售出库存的分组。
        """
        unsold_count = func.sum(
            case((model.Inventory.is_sold == 0, 1), else_=0)
        ).label("unsold_count")
        query = (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                self._group_time_expression(use_item_time),
                func.count(1),
                unsold_count,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .having(unsold_count > 0)
            .order_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .limit(limit)
            .offset(offset)
        )
        return query.all()

    # 分组获取
    def get_sold_inventory_and_count_group_by_batch_brand_name(
        self, use_item_time: bool = False
    ) -> list[tuple[str, str, str, datetime, int, int]]:
        """获取已售出的商品数量"""
        return (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                self._group_time_expression(use_item_time),
                func.count(1),
                model.Inventory.return_times,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .filter(model.Inventory.is_sold == 1)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .all()
        )

    def get_unsold_inventory_and_count_group_by_batch_brand_name(
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        use_item_time: bool = False,
    ) -> list[Tuple[str, str, str, datetime, int, int]]:
        """获取未售出的商品数量"""
        return (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                self._group_time_expression(use_item_time),
                func.count(1),
                model.Inventory.return_times,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .filter(model.Inventory.is_sold == 0)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .limit(limit)
            .offset(offset)
            .all()
        )

    def get_all_inventory_and_count_group_by_batch_brand_name(
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        use_item_time: bool = False,
    ) -> list[tuple[str, str, str, datetime, int, int]]:
        """获取所有的商品数量"""
        return (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                self._group_time_expression(use_item_time),
                func.count(1),
                model.Inventory.return_times,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .limit(limit)
            .offset(offset)
            .all()
        )


if __name__ == "__main__":
    from pprint import pprint

    g = GetAttributeService()
    # print(g.get_latest_batch_serial_number())
    # pprint(g.get_all_inventory_and_count_group_by_batch_brand_name())
    pprint(g.get_latest_batch_serial_number())
    pprint(g.get_latest_wave_serial_number())
