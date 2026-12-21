from sqlalchemy import false, func
from sqlalchemy.orm import Query

from src.core import dict_typing
from src.common.database.entity import model
from src.common.database.query_filter import AttrFilter, TimeFilter, TimeFilterEnum
from src.common.database.service.get_attribute_service import GetAttributeService
from src.common.database.service.get_model_service import GetModelService
from src.common.database.utils import convert
from src.common.database.utils.money import Money
from src.common.database.utils.serial_number import BatchSerialNumberLimitError
from src.common.database.utils.time_basis import TimeBasis


class HomeController:
    def __init__(self):
        self._get_model_service = GetModelService()
        self._get_attribute_service = GetAttributeService()

    def get_current_batch_name(self) -> str:
        try:
            batch_serial_number = (
                self._get_attribute_service.get_latest_batch_serial_number()
            )
        except BatchSerialNumberLimitError:
            # 达到上限时展示数据库中实际存在的最新批次，不触发创建
            persisted = (
                self._get_attribute_service.get_latest_persisted_batch_serial_number()
            )
            if persisted is None:
                return "暂无批次"
            batch_serial_number = persisted
        return convert.BatchConverter.convert_batch_serial_number_to_batch_name(
            batch_serial_number
        )

    def get_current_wave_name(self) -> str:
        return convert.WaveConverter.convert_wave_serial_number_to_wave_name(
            self._get_attribute_service.get_latest_wave_serial_number()
        )

    def get_current_item_quantity(self) -> int:
        return self._get_unsold_inventory_this_month_query().count()

    def get_current_money(self) -> float:
        query = self._get_unsold_inventory_this_month_query()
        total_cents = query.with_entities(
            func.coalesce(func.sum(model.Inventory.price_cents), 0)
        ).scalar()
        return Money.from_cents(int(total_cents or 0))

    def get_current_storage(self) -> int:
        query = self._get_model_service.get_all_inventory()
        if TimeBasis.uses_item_time():
            query = query.filter(
                model.Inventory.created_at >= TimeBasis.current_month_start()
            )
        else:
            query = TimeFilter.inventory_created_time(
                query, time_filter_enum=TimeFilterEnum.Month
            )
        return query.count()

    def get_current_retrieval(self) -> int:
        """获取本月有出库波次关联的已出库库存件数。

        Returns:
            本月已出库件数。
        """
        wave_ids = self._current_month_wave_ids()
        if not wave_ids:
            return 0
        return (
            self._get_model_service.get_all_inventory()
            .filter(
                model.Inventory.wave_id.in_(wave_ids),
                model.Inventory.is_sold == 1,
            )
            .count()
        )

    def get_current_inventory_count(self) -> int:
        """获取当前未出库的库存件数。

        Returns:
            当前仍在库的库存件数。
        """
        query = self._get_model_service.get_all_inventory()
        query = AttrFilter.inventory_is_sold(query, 0)
        return query.count()

    def get_all_batch_number(self) -> int:
        return self._get_model_service.get_all_batch().count()

    def get_all_wave_number(self) -> int:
        return self._get_model_service.get_all_wave().count()

    def get_all_item_quantity(self) -> int:
        return self._get_model_service.get_all_inventory().count()

    def get_all_money(self) -> float:
        total_cents = self._get_model_service.get_all_inventory().with_entities(
            func.coalesce(func.sum(model.Inventory.price_cents), 0)
        ).scalar()
        return Money.from_cents(int(total_cents or 0))

    def get_all_storage(self) -> int:
        return self._get_model_service.get_all_inventory().count()

    def get_all_retrieval(self) -> int:
        query = self._get_model_service.get_all_inventory()
        query = AttrFilter.inventory_is_sold(query, 1)
        return query.count()

    def get_current_retrieval_brand_chart_data(
        self, display_count: int
    ) -> list[dict_typing.BrandRetrievalChartDict]:
        """获取本月出库数量最多的品牌。

        Args:
            display_count: 图表展示的品牌数量，只允许 5 或 10。

        Returns:
            按出库件数降序排列的品牌与件数。

        Raises:
            ValueError: 品牌数量不是 5 或 10。
        """
        if display_count not in (5, 10):
            raise ValueError("首页品牌出库排行数量只能设置为 5 或 10")

        wave_ids = self._current_month_wave_ids()
        if not wave_ids:
            return []
        count = func.count(model.Inventory.id)
        query = (
            self._get_model_service.get_all_inventory()
            .with_entities(model.Inventory.brand, count)
            .filter(
                model.Inventory.wave_id.in_(wave_ids),
                model.Inventory.is_sold == 1,
            )
        )
        result = (
            query.group_by(model.Inventory.brand)
            .order_by(count.desc(), model.Inventory.brand.asc())
            .limit(display_count)
            .all()
        )
        return [
            dict_typing.BrandRetrievalChartDict(brand=row[0], retrieval_number=row[1])
            for row in result
        ]

    # 下面是点击 card 之后出现的表格的数据
    def get_current_batch_card_data(self) -> list[dict_typing.BatchCardDict]:
        month_begin = TimeBasis.current_month_start()
        counts_query = self._get_model_service.get_all_inventory().with_entities(
            model.Inventory.batch_id, func.count(model.Inventory.id)
        )
        if TimeBasis.uses_item_time():
            counts_query = counts_query.filter(
                model.Inventory.created_at >= month_begin
            )
        else:
            batch_ids = self._current_month_batch_ids()
            if not batch_ids:
                return []
            counts_query = counts_query.filter(model.Inventory.batch_id.in_(batch_ids))
        counts = dict(
            counts_query.filter(model.Inventory.is_sold == 0)
            .group_by(model.Inventory.batch_id)
            .all()
        )
        if not counts:
            return []
        batch_rows = (
            self._get_model_service.get_all_batch()
            .with_entities(
                model.Batch.id,
                model.Batch.batch_serial_number,
                model.Batch.created_time,
            )
            .filter(model.Batch.id.in_(list(counts.keys())))
            .order_by(model.Batch.created_time.desc())
            .all()
        )
        return [
            dict_typing.BatchCardDict(
                batch_serial_number=row[1],
                batch_created_time=row[2],
                item_quantity=counts[row[0]],
            )
            for row in batch_rows
        ]

    def get_all_batch_card_data(self) -> list[dict_typing.BatchCardDict]:
        result = (
            (
                self._get_model_service.get_custom_query(
                    model.Batch.batch_serial_number,
                    model.Batch.created_time,
                    func.count(model.Inventory.id),
                )
                .join(
                    model.Inventory,
                    model.Inventory.batch_id == model.Batch.id,
                    isouter=True,
                )
                .group_by(model.Batch.id)
            )
            .order_by(model.Batch.created_time.desc())
            .all()
        )

        result_dict: list[dict_typing.BatchCardDict] = [
            dict_typing.BatchCardDict(
                batch_serial_number=r[0],
                batch_created_time=r[1],
                item_quantity=r[2],
            )
            for r in result
        ]
        return result_dict

    def get_current_wave_card_data(self) -> list[dict_typing.WaveCardDict]:
        wave_ids = self._current_month_wave_ids()
        if not wave_ids:
            return []
        counts = dict(
            self._get_model_service.get_all_inventory()
            .with_entities(model.Inventory.wave_id, func.count(model.Inventory.id))
            .filter(
                model.Inventory.wave_id.in_(wave_ids),
                model.Inventory.is_sold == 1,
            )
            .group_by(model.Inventory.wave_id)
            .all()
        )
        if not counts:
            return []
        wave_rows = (
            self._get_model_service.get_all_wave()
            .with_entities(
                model.Wave.id,
                model.Wave.wave_serial_number,
                model.Wave.created_time,
            )
            .filter(model.Wave.id.in_(list(counts.keys())))
            .order_by(model.Wave.created_time.desc())
            .all()
        )
        return [
            dict_typing.WaveCardDict(
                wave_serial_number=row[1],
                wave_created_time=row[2],
                item_quantity=counts[row[0]],
            )
            for row in wave_rows
        ]

    def get_all_wave_card_data(self) -> list[dict_typing.WaveCardDict]:
        result = (
            (
                self._get_model_service.get_custom_query(
                    model.Wave.wave_serial_number,
                    model.Wave.created_time,
                    func.count(model.Inventory.id),
                )
                .join(
                    model.Inventory,
                    model.Inventory.wave_id == model.Wave.id,
                    isouter=True,
                )
                .group_by(model.Wave.id)
            )
            .order_by(model.Wave.created_time.desc())
            .all()
        )
        result_dict: list[dict_typing.WaveCardDict] = [
            dict_typing.WaveCardDict(
                wave_serial_number=r[0], wave_created_time=r[1], item_quantity=r[2]
            )
            for r in result
        ]
        return result_dict

    def get_current_item_quantity_card_data(
        self,
    ) -> list[dict_typing.ItemQuantityCardDict]:
        query = self._apply_current_inbound_filter(
            self._get_model_service.get_all_inventory().with_entities(
                model.Inventory.item_name, model.Inventory.brand, func.count(1)
            )
        )
        result = (
            query.where(model.Inventory.is_sold == 0)
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.count(1).desc())
            .all()
        )
        return [
            dict_typing.ItemQuantityCardDict(
                name=r[0], brand=r[1], item_quantity=r[2]
            )
            for r in result
        ]

    def get_all_item_quantity_card_data(self) -> list[dict_typing.ItemQuantityCardDict]:
        result = (
            self._get_model_service.get_all_inventory()
            .with_entities(
                model.Inventory.item_name, model.Inventory.brand, func.count(1)
            )
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.count(1).desc())
            .all()
        )
        return [
            dict_typing.ItemQuantityCardDict(
                name=r[0], brand=r[1], item_quantity=r[2]
            )
            for r in result
        ]

    def get_current_money_card_data(self) -> list[dict_typing.MoneyCardDict]:
        query = self._apply_current_inbound_filter(
            self._get_model_service.get_all_inventory().with_entities(
                model.Inventory.item_name,
                model.Inventory.brand,
                func.sum(model.Inventory.price_cents),
            )
        )
        result = (
            query.where(model.Inventory.is_sold == 0)
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.sum(model.Inventory.price_cents).desc())
            .all()
        )
        return [
            dict_typing.MoneyCardDict(
                name=r[0], brand=r[1], price=Money.from_cents(int(r[2] or 0))
            )
            for r in result
        ]

    def get_all_money_card_data(self) -> list[dict_typing.MoneyCardDict]:
        result = (
            self._get_model_service.get_all_inventory()
            .with_entities(
                model.Inventory.item_name,
                model.Inventory.brand,
                func.sum(model.Inventory.price_cents),
            )
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.sum(model.Inventory.price_cents).desc())
            .all()
        )
        return [
            dict_typing.MoneyCardDict(
                name=r[0], brand=r[1], price=Money.from_cents(int(r[2] or 0))
            )
            for r in result
        ]

    def get_current_storage_card_data(self) -> list[dict_typing.StorageCardDict]:
        query = self._apply_current_inbound_filter(
            self._get_model_service.get_all_inventory().with_entities(
                model.Inventory.item_name, model.Inventory.brand, func.count(1)
            )
        )
        result = (
            query.where(model.Inventory.is_sold == 0)
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.count(1).desc())
            .all()
        )
        return [
            dict_typing.StorageCardDict(
                name=r[0], brand=r[1], storage_number=r[2]
            )
            for r in result
        ]

    def get_all_storage_card_data(self) -> list[dict_typing.StorageCardDict]:
        result = (
            self._get_model_service.get_all_inventory()
            .with_entities(
                model.Inventory.item_name, model.Inventory.brand, func.count(1)
            )
            .where(model.Inventory.is_sold == 0)
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.count(1).desc())
            .all()
        )
        return [
            dict_typing.StorageCardDict(
                name=r[0], brand=r[1], storage_number=r[2]
            )
            for r in result
        ]

    def get_current_retrieval_card_data(self) -> list[dict_typing.RetrievalCardDict]:
        """获取本月按商品和品牌汇总的出库明细。"""
        wave_ids = self._current_month_wave_ids()
        if not wave_ids:
            return []
        result = (
            self._get_model_service.get_all_inventory()
            .with_entities(
                model.Inventory.item_name, model.Inventory.brand, func.count(1)
            )
            .where(
                model.Inventory.wave_id.in_(wave_ids),
                model.Inventory.is_sold == 1,
            )
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.count(1).desc())
            .all()
        )
        return [
            dict_typing.RetrievalCardDict(
                name=r[0], brand=r[1], retrieval_number=r[2]
            )
            for r in result
        ]

    def get_all_retrieval_card_data(self) -> list[dict_typing.RetrievalCardDict]:
        result = (
            self._get_model_service.get_all_inventory()
            .with_entities(
                model.Inventory.item_name, model.Inventory.brand, func.count(1)
            )
            .where(model.Inventory.is_sold == 1)
            .group_by(model.Inventory.item_name, model.Inventory.brand)
            .order_by(func.count(1).desc())
            .all()
        )
        return [
            dict_typing.RetrievalCardDict(
                name=r[0], brand=r[1], retrieval_number=r[2]
            )
            for r in result
        ]

    def _current_month_batch_ids(self) -> list[int]:
        """查询本月创建的批次 id 列表（数量很小，避免子查询导致规划器选错索引）。"""
        rows = (
            self._get_model_service.get_all_batch()
            .with_entities(model.Batch.id)
            .filter(model.Batch.created_time >= TimeBasis.current_month_start())
            .all()
        )
        return [int(row[0]) for row in rows]

    def _current_month_wave_ids(self) -> list[int]:
        """查询本月创建的波次 id 列表。"""
        rows = (
            self._get_model_service.get_all_wave()
            .with_entities(model.Wave.id)
            .filter(model.Wave.created_time >= TimeBasis.current_month_start())
            .all()
        )
        return [int(row[0]) for row in rows]

    def _apply_current_inbound_filter(self, query: Query) -> Query:
        """按当前统计口径筛选本月入库的库存。"""
        month_begin = TimeBasis.current_month_start()
        if TimeBasis.uses_item_time():
            return query.where(model.Inventory.created_at >= month_begin)
        batch_ids = self._current_month_batch_ids()
        if not batch_ids:
            return query.where(false())
        return query.where(model.Inventory.batch_id.in_(batch_ids))

    def _get_unsold_inventory_this_month_query(self) -> Query:
        result = self._get_model_service.get_all_inventory()
        if TimeBasis.uses_item_time():
            result = result.filter(
                model.Inventory.created_at >= TimeBasis.current_month_start()
            )
        else:
            result = TimeFilter.inventory_created_time(
                result, time_filter_enum=TimeFilterEnum.Month
            )
        result = AttrFilter.inventory_is_sold(result, 0)
        return result


if __name__ == "__main__":
    from pprint import pprint

    h = HomeController()
    pprint(h.get_all_storage_card_data())
