from datetime import date, datetime, time, timedelta
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt
from sqlalchemy.orm import Query
from sqlalchemy.sql import sqltypes

from src.common.database.entity import model
from src.common.database.service.database_analysis_service import (
    DatabaseAnalysisService,
)
from src.common.database.service.get_attribute_service import (
    GetAttributeService,
    GetModelService,
)
from src.common.database.utils import convert
from src.common.database.utils.money import Money
from src.core.enums import BasicSearchCombboxOperationEnum
from src.core.wms_dataclass import (
    BasicSearchDataclass,
    BasicSearchParameterDataclass,
    Ean13RangeItemDataclass,
    InventoryBatchSummaryDataclass,
    InventorySummaryDataclass,
    InventoryWaveSummaryDataclass,
    OutOfStockDataclass,
    ReturnTimesDataclass,
    ReturnTimesDetailDataclass,
    ReturnTimesSummaryDataclass,
    UnsalableDataclass,
)


class DatabasePluginController:
    def __init__(self):
        self._get_attribute_service = GetAttributeService()
        self._get_model_service = GetModelService()
        self._analysis_service = DatabaseAnalysisService()

    @staticmethod
    def _to_datetime(value: object) -> datetime:
        """把原生 SQL 查询返回的日期时间文本转换为 datetime。"""
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        raise TypeError(f"无法解析数据库日期时间值: {value!r}")

    def _get_unsold_sale_summary(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[tuple[str, str, str, int, int, int, float]]:
        """从一次 SQL 分组汇总结果生成 (名称, 品牌, 批次, 入库天数, 库存量, 总数, 存货率)。"""
        rows = self._get_attribute_service.get_sale_summary_group_by_batch_brand_name(
            limit=limit, offset=offset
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

    def get_inventory_summary_groups(
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[InventorySummaryDataclass], int]:
        """获取库存汇总第一级的分组数据与分组总数。"""
        rows, total_count = self._analysis_service.get_inventory_summary_groups(
            limit=limit, offset=offset
        )
        return [
            InventorySummaryDataclass(
                品牌名称=brand,
                产品名称=item_name,
                总件数=total,
                在库件数=unsold,
                已售件数=sold,
            )
            for brand, item_name, total, unsold, sold in rows
        ], total_count

    def get_inventory_batch_ranges(
        self,
        brand: str,
        item_name: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[InventoryBatchSummaryDataclass], int]:
        """获取库存汇总按批次归类的 EAN13 连续区间。"""
        rows, total_count = self._analysis_service.get_inventory_batch_ranges(
            brand, item_name, limit=limit, offset=offset
        )
        return [
            InventoryBatchSummaryDataclass(
                批次编号=str(batch_serial),
                入库日期=self._to_datetime(batch_time).date(),
                起始EAN13=convert.EAN13Converter.convert_id_to_ean13(
                    int(start_id)
                ),
                结束EAN13=convert.EAN13Converter.convert_id_to_ean13(int(end_id)),
                件数=int(item_count),
                在库件数=int(unsold),
                已售件数=int(sold),
            )
            for batch_serial, batch_time, start_id, end_id, item_count, unsold, sold in rows
        ], total_count

    def get_inventory_wave_ranges(
        self,
        brand: str,
        item_name: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[InventoryWaveSummaryDataclass], int]:
        """获取库存汇总按波次归类的 EAN13 连续区间。"""
        rows, total_count = self._analysis_service.get_inventory_wave_ranges(
            brand, item_name, limit=limit, offset=offset
        )
        return [
            InventoryWaveSummaryDataclass(
                波次编号=str(wave_serial),
                出库日期=(
                    self._to_datetime(wave_time).date()
                    if wave_time is not None
                    else None
                ),
                起始EAN13=convert.EAN13Converter.convert_id_to_ean13(
                    int(start_id)
                ),
                结束EAN13=convert.EAN13Converter.convert_id_to_ean13(int(end_id)),
                件数=int(item_count),
                在库件数=int(unsold),
                已售件数=int(sold),
            )
            for wave_serial, wave_time, start_id, end_id, item_count, unsold, sold in rows
        ], total_count

    def get_unsold_ranges(
        self,
        brand: str,
        item_name: str,
        batch_serials: list[str],
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, datetime, int, int, int]], int]:
        """获取指定批次内未售件的 EAN13 连续区间原始行。"""
        rows, total_count = self._analysis_service.get_unsold_ranges(
            brand,
            item_name,
            batch_serials,
            limit=limit,
            offset=offset,
        )
        return [
            (
                str(batch_serial),
                self._to_datetime(batch_time),
                int(start_id),
                int(end_id),
                int(item_count),
            )
            for batch_serial, batch_time, start_id, end_id, item_count in rows
        ], total_count

    def get_return_summary_groups(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[ReturnTimesSummaryDataclass], int]:
        """获取查看退货第一级的分组数据与分组总数。"""
        rows, total_count = self._analysis_service.get_return_summary_groups(
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
        )
        return [
            ReturnTimesSummaryDataclass(
                品牌名称=brand,
                产品名称=item_name,
                退货件数=item_count,
                累计退货次数=return_sum,
            )
            for brand, item_name, item_count, return_sum in rows
        ], total_count

    def get_return_ranges(
        self,
        brand: str,
        item_name: str,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[ReturnTimesDetailDataclass], int]:
        """获取查看退货第二级的 EAN13 连续区间。"""
        rows, total_count = self._analysis_service.get_return_ranges(
            brand,
            item_name,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
        )
        return [
            ReturnTimesDetailDataclass(
                批次编号=str(batch_serial),
                入库日期=self._to_datetime(batch_time).date(),
                起始EAN13=convert.EAN13Converter.convert_id_to_ean13(
                    int(start_id)
                ),
                结束EAN13=convert.EAN13Converter.convert_id_to_ean13(int(end_id)),
                件数=int(item_count),
                退货次数合计=int(return_sum or 0),
            )
            for batch_serial, batch_time, start_id, end_id, item_count, return_sum in rows
        ], total_count

    @staticmethod
    def _matching_range_ids(
        start_id: int,
        end_id: int,
        ean13_filter: str,
    ) -> list[int]:
        """在连续区间内筛选完整 EAN13 包含输入文本的库存 id。"""
        if start_id > end_id or not ean13_filter or not ean13_filter.isdigit():
            return []
        if len(ean13_filter) == 13:
            candidate = int(ean13_filter[:12])
            if (
                start_id <= candidate <= end_id
                and convert.EAN13Converter.format_id_to_ean13(candidate)
                == ean13_filter
            ):
                return [candidate]
            return []
        return [
            item_id
            for item_id in range(start_id, end_id + 1)
            if ean13_filter
            in convert.EAN13Converter.format_id_to_ean13(item_id)
        ]

    def get_range_detail_page(
        self,
        start_id: int,
        end_id: int,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        ean13_filter: str = "",
    ) -> tuple[list[Ean13RangeItemDataclass], int]:
        """获取 EAN13 区间展开后的分页明细与筛选后总件数。

        Args:
            start_id: 区间起始库存 id。
            end_id: 区间结束库存 id。
            limit: 返回条数上限。
            offset: 偏移量。
            ean13_filter: 可选的 EAN13 输入过滤文本（支持完整或部分号码）。

        Returns:
            当前页明细列表与符合过滤条件的总件数。
        """
        filter_text = "".join(ean13_filter.split())
        if filter_text:
            matching_ids = self._matching_range_ids(
                start_id, end_id, filter_text
            )
            total_count = len(matching_ids)
            page_offset = offset or 0
            if limit is not None:
                page_ids = matching_ids[page_offset : page_offset + limit]
            else:
                page_ids = matching_ids[page_offset:]
            if not page_ids:
                return [], total_count
            query = (
                self._get_model_service.get_all_data()
                .filter(model.Inventory.id.in_(page_ids))
                .order_by(model.Inventory.id)
            )
        else:
            total_count = max(0, end_id - start_id + 1)
            query = (
                self._get_model_service.get_all_data()
                .filter(
                    model.Inventory.id >= start_id,
                    model.Inventory.id <= end_id,
                )
                .order_by(model.Inventory.id)
            )
            if limit is not None:
                query = query.limit(limit)
            if offset is not None:
                query = query.offset(offset)
        rows = [
            Ean13RangeItemDataclass(
                EAN13码=convert.EAN13Converter.convert_id_to_ean13(each[0].id),
                产品名称=str(each[0].item_name),
                品牌名称=str(each[0].brand),
                批次编号=str(each[1].batch_serial_number),
                波次编号=str(each[2].wave_serial_number) if each[2] else "",
                入库日期=each[1].created_time.date(),
                是否售出=bool(each[0].is_sold),
                退货次数=each[0].return_times,
                价格=each[0].price,
            )
            for each in query.all()
        ]
        return rows, total_count

    def get_range_detail_items(
        self,
        start_id: int,
        end_id: int,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        ean13_filter: str = "",
    ) -> list[Ean13RangeItemDataclass]:
        """获取 EAN13 区间展开后的逐件库存明细。"""
        rows, _ = self.get_range_detail_page(
            start_id,
            end_id,
            limit=limit,
            offset=offset,
            ean13_filter=ean13_filter,
        )
        return rows

    def _build_return_query(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> Query:
        """构建退货数据查询并应用可选日期范围（含起止日期）。"""
        time_column = model.Batch.created_time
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
        return [
            BasicSearchDataclass(
                Ean13码=convert.EAN13Converter.convert_id_to_ean13(each[0].id),
                商品名称=str(each[0].item_name),
                品牌名称=str(each[0].brand),
                价格=each[0].price,
                批次编号=str(each[1].batch_serial_number),
                入库时间=each[1].created_time,
                入库天数=(today - each[1].created_time).days,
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
        if parameter.has_storage_days:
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
        storage_time_column = model.Batch.created_time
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
        if not apply_ordering:
            return all_data
        if parameter.has_sort:
            sort_column_model = self._get_sort_column(parameter.sort_by)
            sort_order_qt = self._get_sort_order(parameter.sort_order)
            if sort_order_qt == Qt.SortOrder.AscendingOrder:
                all_data = all_data.order_by(sort_column_model)
            elif sort_order_qt == Qt.SortOrder.DescendingOrder:
                all_data = all_data.order_by(sort_column_model.desc())
        else:
            all_data = all_data.order_by(model.Inventory.id)
        return all_data.limit(limit).offset(offset)

    def _get_sort_column(self, sort_by: str) -> sqltypes:
        """将字符串转换成sqlalchemy的列类型"""
        str2model_dict = {
            "Ean13码": model.Inventory.id,
            "商品名称": model.Inventory.item_name,
            "品牌名称": model.Inventory.brand,
            "价格": model.Inventory.price_cents,
            "批次编号": model.Batch.batch_serial_number,
            "入库时间": model.Batch.created_time,
            "入库天数": model.Batch.created_time,
            "退货次数": model.Inventory.return_times,
            "波次编号": model.Wave.wave_serial_number,
            "出库时间": model.Wave.created_time,
            "是否售出": model.Inventory.is_sold,
        }
        return str2model_dict.get(sort_by)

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
