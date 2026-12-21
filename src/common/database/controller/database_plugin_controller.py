from datetime import date, datetime, time, timedelta
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt
from sqlalchemy.orm import Query
from sqlalchemy.sql import sqltypes

from src.common.database.entity import model
from src.common.database.service.get_attribute_service import (
    GetAttributeService,
    GetModelService,
)
from src.common.database.utils import convert
from src.common.database.utils.money import Money
from src.common.database.utils.time_basis import TimeBasis
from src.core.enums import BasicSearchCombboxOperationEnum, DatabasePresetViewEnum
from src.core.wms_dataclass import (
    BasicSearchDataclass,
    BasicSearchParameterDataclass,
    OutOfStockDataclass,
    ReturnTimesDataclass,
    UnsalableDataclass,
)


class DatabasePluginController:
    def __init__(self):
        self._get_attribute_service = GetAttributeService()
        self._get_model_service = GetModelService()

    def _get_unsold_sale_summary(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[tuple[str, str, str, int, int, int, float]]:
        """从一次 SQL 分组汇总结果生成 (名称, 品牌, 批次, 入库天数, 库存量, 总数, 存货率)。"""
        use_item_time = TimeBasis.uses_item_time()
        rows = self._get_attribute_service.get_sale_summary_group_by_batch_brand_name(
            limit=limit, offset=offset, use_item_time=use_item_time
        )
        today = datetime.now().date()
        summary: list[tuple[str, str, str, int, int, int, float]] = []
        for item_name, brand, batch_serial, batch_time, total_count, unsold_count in rows:
            stay_days = (today - batch_time.date()).days
            rate = round((unsold_count / total_count), 6) * 100
            summary.append(
                (
                    str(item_name),
                    str(brand),
                    str(batch_serial),
                    stay_days,
                    int(unsold_count),
                    int(total_count),
                    rate,
                )
            )
        return summary

    def get_unsalable_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> List[UnsalableDataclass]:
        """获取滞销分组数据。

        Returns:
            滞销数据列表（按批次、品牌、商品顺序）。
        """
        return [
            UnsalableDataclass(
                商品名称=item_name,
                品牌名称=brand,
                批次编号=batch_serial,
                入库天数=stay_days,
                库存量=unsold_count,
                总数=total_count,
                存货率=rate,
            )
            for item_name, brand, batch_serial, stay_days, unsold_count, total_count, rate in self._get_unsold_sale_summary(
                limit=limit, offset=offset
            )
        ]

    def get_out_of_stock_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> List[OutOfStockDataclass]:
        """获取脱销分组数据（与滞销使用同一套分组汇总）。

        Returns:
            脱销数据列表（按批次、品牌、商品顺序）。
        """
        return [
            OutOfStockDataclass(
                商品名称=item_name,
                品牌名称=brand,
                批次编号=batch_serial,
                入库天数=stay_days,
                库存量=unsold_count,
                总数=total_count,
                存货率=rate,
            )
            for item_name, brand, batch_serial, stay_days, unsold_count, total_count, rate in self._get_unsold_sale_summary(
                limit=limit, offset=offset
            )
        ]

    def _build_return_query(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> Query:
        """构建退货数据查询并应用可选日期范围（含起止日期）。"""
        time_column = (
            model.Inventory.created_at
            if TimeBasis.uses_item_time()
            else model.Batch.created_time
        )
        query = self._get_model_service.get_custom_query(
            model.Inventory.id,
            model.Inventory.item_name,
            model.Inventory.brand,
            model.Batch.batch_serial_number,
            time_column,
            model.Inventory.return_times,
        ).join(model.Batch, model.Inventory.batch_id == model.Batch.id)
        query = query.filter(model.Inventory.return_times > 0)
        if start_date is not None:
            query = query.filter(
                time_column >= datetime.combine(start_date, time.min)
            )
        if end_date is not None:
            query = query.filter(
                time_column
                < datetime.combine(end_date + timedelta(days=1), time.min)
            )
        return query

    def get_return_data_total(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        """统计退货记录总数，支持可选日期范围。"""
        return self._build_return_query(start_date, end_date).count()

    def get_return_data(
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[ReturnTimesDataclass]:
        """分页获取退货数据，支持可选日期范围。"""
        query = self._build_return_query(start_date, end_date)
        query = query.order_by(model.Inventory.return_times.desc())
        query = query.limit(limit).offset(offset)
        data = query.all()
        if not data:
            return []
        return [
            ReturnTimesDataclass(
                商品名称=row[1],
                品牌名称=row[2],
                批次编号=row[3],
                入库时间=row[4],
                退货次数=row[5],
                Ean13码=convert.EAN13Converter.convert_id_to_ean13(row[0]),
            )
            for row in data
        ]

    def get_basic_search_data(
        self,
        parameter: BasicSearchParameterDataclass,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[BasicSearchDataclass]:
        """获取基础搜索数据"""
        # 获取所有数据
        # ['商品名称', '品牌', '批次号', '入库时间', '存库天数', '退货次数', '波次编号', '出库时间', '是否售出', 'EAN13']
        all_data = self._modify_query_based_on_conditions(
            parameter, limit, offset
        ).all()

        today = datetime.now()
        use_item_time = TimeBasis.uses_item_time()

        def storage_time_of(each) -> datetime:
            """按统计口径返回商品入库时间。"""
            if use_item_time:
                return each[0].created_at
            return each[1].created_time

        return [
            BasicSearchDataclass(
                Ean13码=convert.EAN13Converter.convert_id_to_ean13(each[0].id),
                商品名称=str(each[0].item_name),
                品牌名称=str(each[0].brand),
                价格=each[0].price,
                批次编号=str(each[1].batch_serial_number),
                入库时间=storage_time_of(each),
                入库天数=(today - storage_time_of(each)).days,
                退货次数=each[0].return_times,
                波次编号=str(each[2].wave_serial_number if each[2] else ""),
                出库时间=each[2].created_time if each[2] else None,
                是否售出=bool(each[0].is_sold),
                操作人=each[0].created_by,
            )
            for each in all_data
        ]

    def get_basic_search_total(self, parameter: BasicSearchParameterDataclass) -> int:
        """获取基础搜索的总数；不依赖批次/波次表时直接用库存表索引计数。"""
        if self._can_count_without_relations(parameter):
            query = self._get_model_service.get_all_inventory()
            query = self._apply_inventory_conditions(query, parameter)
            query = self._apply_storage_days_condition(query, parameter)
            query = self._apply_preset_filter(query, parameter, inventory_only=True)
            return query.count()
        return self._modify_query_based_on_conditions(
            parameter, apply_ordering=False
        ).count()

    @staticmethod
    def _can_count_without_relations(
        parameter: BasicSearchParameterDataclass,
    ) -> bool:
        """判断计数查询是否可以省略 batch/wave 联表。"""
        if parameter.batch_serial_number or parameter.wave_serial_number:
            return False
        if parameter.has_storage_days and not TimeBasis.uses_item_time():
            return False
        if parameter.preset_view == DatabasePresetViewEnum.MonthlyOutbound:
            return False
        if (
            parameter.preset_view == DatabasePresetViewEnum.MonthlyInbound
            and not TimeBasis.uses_item_time()
        ):
            return False
        return True

    @staticmethod
    def _apply_inventory_conditions(
        query: Query, parameter: BasicSearchParameterDataclass
    ) -> Query:
        """应用只涉及 inventory 表的筛选条件。"""
        if parameter.ean13:
            query = query.filter(
                model.Inventory.id
                == convert.EAN13Converter.convert_ean13_to_id(parameter.ean13)
            )
        if parameter.name:
            query = query.filter(model.Inventory.item_name.like(f"%{parameter.name}%"))
        if parameter.brand:
            query = query.filter(model.Inventory.brand == parameter.brand)
        if parameter.has_price and parameter.price is not None:
            price_cents = Money.to_cents(parameter.price)
            if parameter.price_operation == BasicSearchCombboxOperationEnum.Equal:
                query = query.filter(model.Inventory.price_cents == price_cents)
            elif parameter.price_operation == BasicSearchCombboxOperationEnum.Greater:
                query = query.filter(model.Inventory.price_cents > price_cents)
            elif parameter.price_operation == BasicSearchCombboxOperationEnum.Less:
                query = query.filter(model.Inventory.price_cents < price_cents)
        if parameter.hide_sold_item:
            query = query.filter(model.Inventory.is_sold == 0)
        if parameter.hide_has_return_item:
            query = query.filter(model.Inventory.return_times == 0)
        return query

    @staticmethod
    def _apply_storage_days_condition(
        query: Query, parameter: BasicSearchParameterDataclass
    ) -> Query:
        """应用“存库天数”筛选条件。"""
        if not parameter.has_storage_days:
            return query
        today = datetime.now()
        storage_time_column = (
            model.Inventory.created_at
            if TimeBasis.uses_item_time()
            else model.Batch.created_time
        )
        storage_days = int(parameter.storage_days or 0)
        storage_days_operation = parameter.storage_days_operation
        if storage_days_operation == BasicSearchCombboxOperationEnum.Equal:
            storage_days += 1
            start_day = (today - timedelta(days=storage_days)).replace(
                hour=0, minute=0, second=0
            )
            end_day = start_day.replace(hour=23, minute=59, second=59)
            return query.filter(
                start_day < storage_time_column, storage_time_column < end_day
            )
        if storage_days_operation == BasicSearchCombboxOperationEnum.Greater:
            storage_days += 1
            return query.filter(
                storage_time_column < today - timedelta(days=storage_days)
            )
        if storage_days_operation == BasicSearchCombboxOperationEnum.Less:
            return query.filter(
                storage_time_column > today - timedelta(days=storage_days)
            )
        return query

    def _apply_preset_filter(
        self,
        query: Query,
        parameter: BasicSearchParameterDataclass,
        *,
        inventory_only: bool,
    ) -> Query:
        """应用预置视图筛选条件。"""
        preset_view = parameter.preset_view
        if preset_view == DatabasePresetViewEnum.InStock:
            return query.filter(model.Inventory.is_sold == 0)
        if preset_view in (
            DatabasePresetViewEnum.MonthlyInbound,
            DatabasePresetViewEnum.MonthlyOutbound,
        ):
            month_start, next_month_start = self._current_month_bounds()
            if preset_view == DatabasePresetViewEnum.MonthlyInbound:
                inbound_time_column = (
                    model.Inventory.created_at
                    if TimeBasis.uses_item_time()
                    else model.Batch.created_time
                )
                return query.filter(
                    inbound_time_column >= month_start,
                    inbound_time_column < next_month_start,
                )
            if not inventory_only:
                return query.filter(
                    model.Inventory.is_sold == 1,
                    model.Wave.created_time >= month_start,
                    model.Wave.created_time < next_month_start,
                )
        return query

    def _modify_query_based_on_conditions(
        self,
        parameter: BasicSearchParameterDataclass,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        *,
        apply_ordering: bool = True,
    ) -> Query[Tuple[model.Inventory, model.Batch, model.Wave]]:
        """根据条件修改查询。"""
        all_data = self._get_model_service.get_all_data()
        all_data = self._apply_inventory_conditions(all_data, parameter)
        all_data = self._apply_storage_days_condition(all_data, parameter)
        if parameter.batch_serial_number:
            all_data = all_data.filter(
                model.Batch.batch_serial_number == parameter.batch_serial_number
            )
        if parameter.wave_serial_number:
            all_data = all_data.filter(
                model.Wave.wave_serial_number == parameter.wave_serial_number
            )
        preset_view = parameter.preset_view
        all_data = self._apply_preset_filter(
            all_data, parameter, inventory_only=False
        )
        if not apply_ordering:
            return all_data
        if parameter.has_sort:
            sort_column_model = self._get_sort_column(parameter.sort_by)
            sort_order_qt = self._get_sort_order(parameter.sort_order)
            if sort_order_qt == Qt.SortOrder.AscendingOrder:
                all_data = all_data.order_by(sort_column_model)
            elif sort_order_qt == Qt.SortOrder.DescendingOrder:
                all_data = all_data.order_by(sort_column_model.desc())
        elif preset_view == DatabasePresetViewEnum.BatchDetail:
            all_data = all_data.order_by(
                model.Batch.batch_serial_number, model.Inventory.id
            )
        else:
            all_data = all_data.order_by(model.Inventory.id)
        return all_data.limit(limit).offset(offset)

    def _get_sort_column(self, sort_by: str) -> sqltypes:
        """将字符串转换成sqlalchemy的列类型"""
        inbound_time_column = (
            model.Inventory.created_at
            if TimeBasis.uses_item_time()
            else model.Batch.created_time
        )
        str2model_dict = {
            "Ean13码": model.Inventory.id,
            "商品名称": model.Inventory.item_name,
            "品牌名称": model.Inventory.brand,
            "价格": model.Inventory.price_cents,
            "批次编号": model.Batch.batch_serial_number,
            "入库时间": inbound_time_column,
            "入库天数": inbound_time_column,
            "退货次数": model.Inventory.return_times,
            "波次编号": model.Wave.wave_serial_number,
            "出库时间": model.Wave.created_time,
            "是否售出": model.Inventory.is_sold,
        }
        return str2model_dict.get(sort_by)

    @staticmethod
    def _current_month_bounds() -> tuple[datetime, datetime]:
        """返回当前自然月的起止时间（左闭右开）。

        Returns:
            本月 1 日 00:00 与下月 1 日 00:00 组成的元组。
        """
        today = datetime.now()
        month_start = datetime(today.year, today.month, 1)
        if today.month == 12:
            next_month_start = datetime(today.year + 1, 1, 1)
        else:
            next_month_start = datetime(today.year, today.month + 1, 1)
        return month_start, next_month_start

    def _get_sort_order(self, sort_order: str) -> Qt.SortOrder:
        """将字符串转换成sqlalchemy的列类型"""
        str2model_dict = {
            "升序": Qt.SortOrder.AscendingOrder,
            "降序": Qt.SortOrder.DescendingOrder,
        }
        return str2model_dict.get(sort_order)


if __name__ == "__main__":
    d = DatabasePluginController()
    # 测试一下get_basic_search_data

    # result = d.get_basic_search_data(parameter)
    #
    # session = get_session()
    #
    # result = session.query(model.Inventory)
    #
    # pprint(result)
    # pprint(result.all())
