from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Optional

import loguru
from PySide6.QtWidgets import QWidget
from typing_extensions import Self

from src.config import cfg
from src.core.wms_dataclass import DataclassBase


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
    table_dataclass: DataclassBase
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

    @classmethod
    def set_current_page(cls, current_page: int) -> None:
        """设置当前页"""
        cls.current_page = current_page

    def bind_query_action(self, callback: Callable[[], None]) -> None:
        """绑定筛选重置或预置视图切换后的刷新回调。

        Args:
            callback: 在插件筛选条件发生重置或预置切换时调用的无参函数。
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
