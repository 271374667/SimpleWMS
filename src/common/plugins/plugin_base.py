import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

import loguru
from PySide6.QtWidgets import QWidget
from typing_extensions import Self

from src.common.database.utils import convert
from src.config import cfg
from src.core.wms_dataclass import DataclassBase, GroupSummaryDataclass

if TYPE_CHECKING:
    from src.common.database.controller.database_plugin_controller import (
        DatabasePluginController,
    )


@dataclass(frozen=True)
class DataQueryOutcome:
    """数据库插件后台查询结果。

    Attributes:
        rows: 当前页的查询结果行。
        total_pages: 查询结果总页数（至少为 1）。
        total_count: 符合条件的记录总数。
    """

    rows: Sequence[DataclassBase]
    total_pages: int
    total_count: int = 0


@dataclass(frozen=True)
class RangeSelection:
    """EAN13 连续区间核对所需的定位信息。

    Attributes:
        start_id: 区间起始库存 id（12 位 EAN13 主体）。
        end_id: 区间结束库存 id。
        count: 区间内件数。
        start_ean13: 起始完整 13 位 EAN13。
        end_ean13: 结束完整 13 位 EAN13。
        title: 展开弹窗使用的分组上下文标题。
    """

    start_id: int
    end_id: int
    count: int
    start_ean13: str
    end_ean13: str
    title: str


class PluginBase:
    plugin_name: str = "PluginBase"
    has_initialize: bool = True

    def __call__(self) -> Self:
        return self

    def get_description(self) -> str:
        """这里设置显示在表格上面对当前状态的描述"""
        raise NotImplementedError("需要实现这个方法")

    def _initialize(self) -> None:
        """这里设置一些初始化的操作,可以为空"""
        raise NotImplementedError("需要实现这个方法")


class DatabasePluginBase(PluginBase):
    plugin_name: str = "DatabasePluginBase"
    has_custom_widget: bool = True
    has_initialize: bool = True
    table_dataclass: type[DataclassBase]
    # 用于控制分页
    total_pages: int = 1
    total_count: int = 0
    current_page: int = 1
    per_page_count: int = cfg.get(cfg.max_table_rows)
    _query_action_callback: Optional[Callable[[], None]] = None

    def __init__(self):
        super().__init__()
        if self.has_initialize:
            self._initialize()

        if self.has_custom_widget:
            self._connect_signals()

    def get_table_dataclass(self) -> type[DataclassBase]:
        """获取当前应展示的数据类表头。"""
        return self.table_dataclass

    def is_hierarchical_view(self) -> bool:
        """当前插件是否支持两级分级查看。"""
        return False

    def reset_view_state(self) -> None:
        """切换插件时恢复视图状态，默认无状态。"""

    @classmethod
    def set_current_page(cls, current_page: int) -> None:
        """设置当前页"""
        cls.current_page = current_page

    def bind_query_action(self, callback: Callable[[], None]) -> None:
        """绑定筛选重置后的刷新回调。

        Args:
            callback: 在插件筛选条件发生重置时调用的无参函数。
        """
        self._query_action_callback = callback

    def _notify_query_action(self) -> None:
        """通知外部筛选条件已变化，需要回到第一页重新查询。"""
        if self._query_action_callback is not None:
            self._query_action_callback()

    def get_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[DataclassBase]:
        """从数据库中获取数据,以供表格显示"""
        raise NotImplementedError("需要实现这个方法")

    def create_query_task(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> Callable[[], DataQueryOutcome]:
        """在主线程采集查询条件，返回可在后台线程执行的查询任务。

        Args:
            limit: 限制返回的数据条数。
            offset: 查询偏移量。

        Returns:
            无参查询函数，在后台线程中调用并返回 ``DataQueryOutcome``。
        """

        def run() -> DataQueryOutcome:
            rows = self.get_data(limit=limit, offset=offset)
            return DataQueryOutcome(
                rows=rows,
                total_pages=self.total_pages,
                total_count=self.total_count,
            )

        return run

    def get_custom_widget(self) -> QWidget:
        """这里返回自定义的widget,之后会被添加到表格上面的组件中"""
        raise NotImplementedError("需要实现这个方法")

    def _connect_signals(self) -> None:
        """这里设置信号与槽的连接,如果没有自定义的widget,则不需要实现这个方法"""
        raise NotImplementedError("需要实现这个方法")

    def get_description(self) -> str:
        """这里设置显示在表格上面对当前状态的描述"""
        raise NotImplementedError("需要实现这个方法")

    def _initialize(self) -> None:
        """这里设置一些初始化的操作,可以为空"""
        raise NotImplementedError("需要实现这个方法")


class HierarchicalDatabasePlugin(DatabasePluginBase):
    """支持两级分级查看的数据库插件基类。

    第一级按品牌与产品名称汇总，第二级展示批次/波次与 EAN13 连续区间。
    """

    level1_table_dataclass: type[DataclassBase]
    level2_table_dataclass: type[DataclassBase]
    _database_plugin_controller: "DatabasePluginController"
    current_level: int = 1
    selected_brand: Optional[str] = None
    selected_item_name: Optional[str] = None

    def __init__(self) -> None:
        self.current_level = 1
        self.selected_brand = None
        self.selected_item_name = None
        super().__init__()

    def is_hierarchical_view(self) -> bool:
        return True

    def reset_view_state(self) -> None:
        self.current_level = 1
        self.selected_brand = None
        self.selected_item_name = None

    def is_detail_level(self) -> bool:
        """当前是否处于第二级明细视图。"""
        return self.current_level == 2

    def get_level2_table_dataclass(self) -> type[DataclassBase]:
        """获取第二级表格数据类，子类可按归类方式切换。"""
        return self.level2_table_dataclass

    def get_table_dataclass(self) -> type[DataclassBase]:
        if self.is_detail_level():
            return self.get_level2_table_dataclass()
        return self.level1_table_dataclass

    def enter_group(self, row: DataclassBase) -> bool:
        """从第一级汇总行进入对应的第二级明细。

        Args:
            row: 第一级汇总数据行。

        Returns:
            进入成功返回 ``True``，否则返回 ``False``。
        """
        if not isinstance(row, GroupSummaryDataclass):
            return False
        self.selected_brand = row.品牌名称
        self.selected_item_name = row.产品名称
        self.current_level = 2
        return True

    def back_to_summary(self) -> bool:
        """返回第一级汇总视图。

        Returns:
            状态发生变化返回 ``True``。
        """
        if self.current_level == 1:
            return False
        self.current_level = 1
        self.selected_brand = None
        self.selected_item_name = None
        return True

    def get_breadcrumb_text(self) -> str:
        """获取第二级面包屑文本。"""
        if (
            self.is_detail_level()
            and self.selected_brand is not None
            and self.selected_item_name is not None
        ):
            return f"{self.selected_brand} / {self.selected_item_name}"
        return self.plugin_name

    def get_range_selection(self, row: DataclassBase) -> Optional[RangeSelection]:
        """将第二级区间行转换为可展开的区间定位信息。"""
        return None

    def create_range_detail_task(
        self,
        selection: RangeSelection,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        ean13_filter: str = "",
    ) -> Callable[[], DataQueryOutcome]:
        """生成展开区间后的逐件明细后台任务。"""
        start_id = selection.start_id
        end_id = selection.end_id
        filter_text = ean13_filter

        def run() -> DataQueryOutcome:
            rows, total_count = (
                self._database_plugin_controller.get_range_detail_page(
                    start_id,
                    end_id,
                    limit=limit,
                    offset=offset,
                    ean13_filter=filter_text,
                )
            )
            return DataQueryOutcome(
                rows=rows,
                total_pages=max(1, math.ceil(total_count / self.per_page_count)),
                total_count=total_count,
            )

        return run

    @staticmethod
    def _make_range_selection(
        start_ean13: str,
        end_ean13: str,
        count: int,
        title: str,
    ) -> RangeSelection:
        """根据起止完整 EAN13 构建区间定位信息。"""
        return RangeSelection(
            start_id=convert.EAN13Converter.convert_ean13_to_id(start_ean13),
            end_id=convert.EAN13Converter.convert_ean13_to_id(end_ean13),
            count=count,
            start_ean13=start_ean13,
            end_ean13=end_ean13,
            title=title,
        )


class Chart:
    """具体的图表"""

    chart_title: str = "chart_title"
    chart_subtilte: str = "chart_subtilte"

    def get_html(self, max_items: Optional[int] = None) -> str:
        """获取图表的 html。

        Args:
            max_items: 最多显示的条目数量，超出部分合并为「其他」；
                为 ``None`` 时展示全部条目。

        Returns:
            图表 HTML 字符串。
        """
        raise NotImplementedError("请在子类中实现该方法")


class ChartSet(PluginBase):
    """图表集合,负责存储上面的Chart"""

    plugin_name: str = ""
    chart_list: list[Chart] = []
    has_initialize: bool = True

    def __init__(self):
        super().__init__()
        # 每个图表集合实例独享自己的图表列表，避免类级列表被重复追加
        self.chart_list = list(type(self).chart_list)
        if self.has_initialize:
            self._initialize()

    def get_html(self, index: int, max_items: Optional[int] = None) -> Optional[str]:
        """获取指定索引图表的 html。

        Args:
            index: 图表在集合中的索引。
            max_items: 最多显示的条目数量，超出部分合并为「其他」。

        Returns:
            图表 HTML 字符串；索引越界时返回 ``None``。
        """
        try:
            return self.chart_list[index].get_html(max_items)
        except IndexError:
            loguru.logger.error(f"当前图表索引{index}超出范围")
            return None

    def get_description(self) -> str:
        """这里设置显示在表格上面对当前状态的描述"""
        raise NotImplementedError("需要实现这个方法")

    def _initialize(self) -> None:
        """这里设置一些初始化的操作,可以为空"""
        raise NotImplementedError("需要实现这个方法")
