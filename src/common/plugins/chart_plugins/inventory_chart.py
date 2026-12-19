"""
关于商品的统计

-[x] 所有的商品的品牌占比百分百饼图
-[ ] 库存中的品牌占比百分比饼图x2(本月和全部)
-[x] 所有卖出的品牌百分比饼图x2(本月和全部）
-[ ] 最近 30 天内各个品牌的售出情况
"""

from typing import Optional

from src.common.database.controller.chart_plugin_controller import ChartPluginController
from src.common.plugins.chart_plugins.chart.chart_base import ChartBase, NoContentHTML
from src.common.plugins.chart_plugins.chart.pie_chart import PieChart
from src.common.plugins.plugin_base import Chart, ChartSet
from src.core.enums import TimeFilterEnum


class _BrandChartBase(Chart):
    """品牌占比饼图的公共实现，统一处理数据聚合与 HTML 渲染。"""

    def __init__(self) -> None:
        self._controller: ChartPluginController = ChartPluginController()
        self._data: list[tuple[str, int]] = []
        self._pie_chart: PieChart | None = None

    def _build_html(self, data: list[tuple[str, int]], max_items: Optional[int]) -> str:
        """按显示上限聚合品牌数据并渲染饼图 HTML。

        Args:
            data: 控制器返回的品牌计数列表。
            max_items: 最多显示的条目数量，超出部分合并为「其他」。

        Returns:
            饼图 HTML；无数据时返回无数据占位页。
        """
        self._data = data
        chart_data = ChartBase.aggregate_top_n(data, max_items)
        if not chart_data:
            self._pie_chart = None
            return NoContentHTML

        self._pie_chart = PieChart(chart_data, self.chart_title, self.chart_subtilte)
        return self._pie_chart.render_html()


class BrandChart1(_BrandChartBase):
    chart_title: str = "全部库存中各个品牌占比"
    chart_subtilte: str = "统计当前库存中所有的商品的品牌占比百分百饼图"

    def get_html(self, max_items: Optional[int] = None) -> str:
        """渲染全部库存中各个品牌占比饼图。"""
        data = self._controller.get_count_groupby_brand()
        return self._build_html(data, max_items)


class BrandChart2(_BrandChartBase):
    chart_title = "本月库存中各个品牌占比"
    chart_subtilte = "统计当前库存中所有的商品的品牌占比百分百饼图"

    def get_html(self, max_items: Optional[int] = None) -> str:
        """渲染本月库存中各个品牌占比饼图。"""
        data = self._controller.get_count_groupby_brand(
            statistic_time=TimeFilterEnum.Month
        )
        return self._build_html(data, max_items)


class BrandChart3(_BrandChartBase):
    chart_title = "过往售出商品中各个品牌占比"
    chart_subtilte = "统计过往全部卖出的商品的品牌占比百分百饼图"

    def get_html(self, max_items: Optional[int] = None) -> str:
        """渲染过往售出商品中各个品牌占比饼图。"""
        data = self._controller.get_count_groupby_brand(
            is_sold=1, statistic_time=TimeFilterEnum.All
        )
        return self._build_html(data, max_items)


class BrandChart4(_BrandChartBase):
    chart_title = "本月售出商品中各个品牌占比"
    chart_subtilte = "统计本月卖出的商品的品牌占比百分百饼图"

    def get_html(self, max_items: Optional[int] = None) -> str:
        """渲染本月售出商品中各个品牌占比饼图。"""
        data = self._controller.get_count_groupby_brand(
            is_sold=1, statistic_time=TimeFilterEnum.Month
        )
        return self._build_html(data, max_items)


class BrandChartSet(ChartSet):
    """用于存放所有的品牌统计图"""

    plugin_name: str = "商品相关数据的统计"

    def _initialize(self) -> None:
        self.chart_list.append(BrandChart1())
        self.chart_list.append(BrandChart2())
        self.chart_list.append(BrandChart3())
        self.chart_list.append(BrandChart4())

    def get_description(self) -> str:
        return "这里是品牌相关数据的统计, 这里会从多个角度展示品牌的数据"
