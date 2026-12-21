from datetime import datetime, timedelta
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

    def get_unsalable_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> List[UnsalableDataclass]:
        """获取滞销数据
        Returns:
            list[UnsalableDataclass]: 滞销数据
                [UnsalableDataclass(物品名称, 品牌, 批次, 在仓库中停留的天数, 存货数量, 总共进货, 存货率)]
        """
        use_item_time = TimeBasis.uses_item_time()
        total_data_after_group = self._get_attribute_service.get_all_inventory_and_count_group_by_batch_brand_name(
            limit=limit, offset=offset, use_item_time=use_item_time
        )
        unsold_data_after_group = self._get_attribute_service.get_unsold_inventory_and_count_group_by_batch_brand_name(
            limit=limit, offset=offset, use_item_time=use_item_time
        )
        today = datetime.now()

        # 根据未销售的数据进行计算
        unsold_data: list[UnsalableDataclass] = []
        for unsold in unsold_data_after_group:
            for total in total_data_after_group:
                if (
                    unsold[0] == total[0]
                    and unsold[1] == total[1]
                    and unsold[2] == total[2]
                ):
                    # 获取在仓库中停留的天数
                    stay_days = (today.date() - total[3].date()).days
                    unsold_data.append(
                        UnsalableDataclass(
                            商品名称=unsold[0],
                            品牌名称=unsold[1],
                            批次编号=unsold[2],
                            入库天数=stay_days,
                            库存量=unsold[4],
                            总数=total[4],
                            存货率=round((unsold[4] / total[4]), 6) * 100,
                        )
                    )
        return unsold_data

    def get_out_of_stock_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> List[OutOfStockDataclass]:
        """获取脱销数据
        因为脱销和滞销的计算逻辑是一样的,所以这里直接调用滞销的方法
        Returns:
            list[UnsalableDataclass]: 脱销数据
                [UnsalableDataclass(物品名称, 品牌, 批次, 在仓库中停留的天数, 存货数量, 总共进货, 存货率)]
        """
        use_item_time = TimeBasis.uses_item_time()
        total_data_after_group = self._get_attribute_service.get_all_inventory_and_count_group_by_batch_brand_name(
            limit=limit, offset=offset, use_item_time=use_item_time
        )
        out_of_stock_data_after_group = self._get_attribute_service.get_unsold_inventory_and_count_group_by_batch_brand_name(
            limit=limit, offset=offset, use_item_time=use_item_time
        )
        today = datetime.now()

        # 根据未销售的数据进行计算
        out_of_stock_data: list[OutOfStockDataclass] = []
        for out_of_stock in out_of_stock_data_after_group:
            for total in total_data_after_group:
                if (
                    out_of_stock[0] == total[0]
                    and out_of_stock[1] == total[1]
                    and out_of_stock[2] == total[2]
                ):
                    # 获取在仓库中停留的天数
                    stay_days = (today.date() - total[3].date()).days
                    out_of_stock_data.append(
                        OutOfStockDataclass(
                            商品名称=out_of_stock[0],
                            品牌名称=out_of_stock[1],
                            批次编号=out_of_stock[2],
                            入库天数=stay_days,
                            库存量=out_of_stock[4],
                            总数=total[4],
                            存货率=round((out_of_stock[4] / total[4]), 6) * 100,
                        )
                    )
        return out_of_stock_data

    def get_return_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[ReturnTimesDataclass]:
        """获取退货数据"""
        # 获取所有数据
        # ['id', '商品名称', '品牌', '批次号', '入库时间', '退货次数', '退货率']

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
        )
        query = query.join(model.Batch, model.Inventory.batch_id == model.Batch.id)
        query = query.order_by(model.Inventory.return_times.desc())
        query = query.filter(model.Inventory.return_times > 0)
        query = query.limit(limit).offset(offset)
        data = query.all()
        if not data:
            return []

        # 将上面的数据转换成下面的数据['商品名称', '品牌', '批次号', '入库时间', '退货次数', 'EAN13']
        return_data: list[ReturnTimesDataclass] = []
        return_data.extend(
            ReturnTimesDataclass(
                商品名称=row[1],
                品牌名称=row[2],
                批次编号=row[3],
                入库时间=row[4],
                退货次数=row[5],
                Ean13码=convert.EAN13Converter.convert_id_to_ean13(row[0]),
            )
            for row in data
        )
        return return_data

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
        """获取基础搜索的总数"""
        query = self._modify_query_based_on_conditions(parameter)
        return query.count()

    def _modify_query_based_on_conditions(
        self,
        parameter: BasicSearchParameterDataclass,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> Query[Tuple[model.Inventory, model.Batch, model.Wave]]:
        """根据条件修改查询"""
        all_data = (
            self._get_model_service.get_all_data()
        )  # [model.Inventory, model.Batch, model.Wave]
        if parameter.ean13:
            all_data = all_data.filter(
                model.Inventory.id
                == convert.EAN13Converter.convert_ean13_to_id(parameter.ean13)
            )
        if parameter.name:
            all_data = all_data.filter(
                model.Inventory.item_name.like(f"%{parameter.name}%")
            )
        if parameter.brand:
            all_data = all_data.filter(model.Inventory.brand == parameter.brand)
        if parameter.has_price and parameter.price is not None:
            price_cents = Money.to_cents(parameter.price)
            if parameter.price_operation == BasicSearchCombboxOperationEnum.Equal:
                all_data = all_data.filter(model.Inventory.price_cents == price_cents)
            elif parameter.price_operation == BasicSearchCombboxOperationEnum.Greater:
                all_data = all_data.filter(model.Inventory.price_cents > price_cents)
            elif parameter.price_operation == BasicSearchCombboxOperationEnum.Less:
                all_data = all_data.filter(model.Inventory.price_cents < price_cents)
        if parameter.batch_serial_number:
            all_data = all_data.filter(
                model.Inventory.batch_id == model.Batch.id
            ).filter(model.Batch.batch_serial_number == parameter.batch_serial_number)
        if parameter.wave_serial_number:
            all_data = all_data.filter(model.Inventory.wave_id == model.Wave.id).filter(
                model.Wave.wave_serial_number == parameter.wave_serial_number
            )
        # 根据存库天数搜索
        has_storage_days = parameter.has_storage_days
        storage_days = parameter.storage_days
        # 这里的逻辑比较复杂,因为create_time这个属性没有办法调用他的date(),所以只能提前获取今天的时间然后做比较
        if has_storage_days:
            today = datetime.now()
            storage_time_column = (
                model.Inventory.created_at
                if TimeBasis.uses_item_time()
                else model.Batch.created_time
            )
            storage_days_operation = parameter.storage_days_operation
            if storage_days_operation == BasicSearchCombboxOperationEnum.Equal:
                storage_days += (
                    1  # 一个bug,如果没有等于号实际上搜索结果为目标结果前一天
                )
                start_day = (today - timedelta(days=storage_days)).replace(
                    hour=0, minute=0, second=0
                )
                end_day = start_day.replace(hour=23, minute=59, second=59)
                all_data = (
                    all_data.filter(model.Inventory.batch_id == model.Batch.id)
                    .filter(start_day < storage_time_column)
                    .filter(storage_time_column < end_day)
                )

            elif storage_days_operation == BasicSearchCombboxOperationEnum.Greater:
                storage_days += (
                    1  # 一个bug,如果没有等于号实际上搜索结果为目标结果前一天
                )
                all_data = all_data.filter(
                    model.Inventory.batch_id == model.Batch.id
                ).filter(
                    storage_time_column < today - timedelta(days=storage_days)
                )

            elif storage_days_operation == BasicSearchCombboxOperationEnum.Less:
                all_data = all_data.filter(
                    model.Inventory.batch_id == model.Batch.id
                ).filter(
                    storage_time_column > today - timedelta(days=storage_days)
                )
        # 预置视图筛选
        preset_view = parameter.preset_view
        if preset_view == DatabasePresetViewEnum.InStock:
            all_data = all_data.filter(model.Inventory.is_sold == 0)
        elif preset_view in (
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
                all_data = all_data.filter(
                    inbound_time_column >= month_start,
                    inbound_time_column < next_month_start,
                )
            else:
                all_data = all_data.filter(
                    model.Inventory.is_sold == 1,
                    model.Wave.created_time >= month_start,
                    model.Wave.created_time < next_month_start,
                )
        elif (
            preset_view == DatabasePresetViewEnum.BatchDetail and not parameter.has_sort
        ):
            all_data = all_data.order_by(
                model.Batch.batch_serial_number, model.Inventory.id
            )
        # 是否排序
        if parameter.has_sort:
            # 默认情况下传递的是字符串,需要转换成sqlalchemy的列类型
            sort_column_model = self._get_sort_column(parameter.sort_by)
            # Qt传入的是[升序, 降序]字符串,需要转换成Qt的枚举类型
            sort_order_qt = self._get_sort_order(parameter.sort_order)

            if sort_order_qt == Qt.SortOrder.AscendingOrder:
                all_data = all_data.order_by(sort_column_model)
            elif sort_order_qt == Qt.SortOrder.DescendingOrder:
                all_data = all_data.order_by(sort_column_model.desc())
        elif preset_view != DatabasePresetViewEnum.BatchDetail:
            # 未指定排序时按库存主键稳定排序，避免新增索引改变 SQLite 返回顺序
            all_data = all_data.order_by(model.Inventory.id)
        # 根据是否隐藏售出
        if parameter.hide_sold_item:
            all_data = all_data.filter(model.Inventory.is_sold == 0)
        # 是否隐藏有退货的
        if parameter.hide_has_return_item:
            all_data = all_data.filter(model.Inventory.return_times == 0)
        # 获取所有数据
        all_data = all_data.limit(limit).offset(offset)
        return all_data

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
