"""绘制本月品牌出库数量排行柱状图。"""

from pyecharts.charts import Bar
from pyecharts.options import (
    AxisOpts,
    InitOpts,
    LabelOpts,
    LegendOpts,
    TitleOpts,
    TooltipOpts,
)

from src.common.plugins.chart_plugins.chart.chart_base import (
    NoContentHTML,
    PyEChartsBase,
)
from src.core.dict_typing import BrandRetrievalChartDict
from src.core.theme import Theme


class MonthlyBrandRetrievalChart(PyEChartsBase):
    """创建按出库件数排序的品牌柱状图。"""

    _data: list[BrandRetrievalChartDict]
    chart: Bar

    def __init__(self, data: list[BrandRetrievalChartDict]) -> None:
        """初始化本月品牌出库柱状图。

        Args:
            data: 按出库件数降序排列的品牌排行数据。
        """
        super().__init__()
        self._data = data
        # 固定 chart_id，让相同数据始终生成完全一致的 HTML，首页切回时可跳过重复加载
        self.chart = Bar(
            init_opts=InitOpts(
                chart_id="home_brand_retrieval_chart",
                theme=self.echarts_theme,
                width=Theme.Chart.WIDTH,
                height="360px",
                bg_color=Theme.Chart.BACKGROUND,
                is_fill_bg_color=True,
            )
        )
        if self._data:
            self._create_chart()

    def get_chart(self) -> Bar:
        """获取柱状图对象。

        Returns:
            已构建的柱状图对象。
        """
        return self.chart

    def render_html(self) -> str:
        """渲染适用于 WebView 的图表页面。

        Returns:
            包含柱状图或无数据提示的 HTML 页面。
        """
        if not self._data:
            return NoContentHTML
        return super().render_html()

    def _create_chart(self) -> None:
        brands = [item["brand"] for item in self._data]
        retrieval_counts = [item["retrieval_number"] for item in self._data]
        self.chart.add_xaxis(brands)
        self.chart.add_yaxis(
            "出库件数",
            retrieval_counts,
            category_gap="45%",
            label_opts=LabelOpts(
                is_show=True,
                position="top",
                formatter="{c}",
                font_size=Theme.Chart.LABEL_SIZE,
                color=Theme.Colors.TEXT_PRIMARY,
                font_family=Theme.Chart.FONT_FAMILY,
            ),
            color=Theme.Colors.BRAND,
        )
        self.chart.set_global_opts(
            title_opts=TitleOpts(is_show=False),
            legend_opts=LegendOpts(is_show=False),
            xaxis_opts=AxisOpts(
                type_="category",
                name="品牌",
                axislabel_opts=LabelOpts(
                    interval=0,
                    rotate=-15,
                    color=Theme.Colors.TEXT_SECONDARY,
                    font_family=Theme.Chart.FONT_FAMILY,
                ),
            ),
            yaxis_opts=AxisOpts(
                type_="value",
                name="件",
                min_=0,
                min_interval=1,
                axislabel_opts=LabelOpts(
                    color=Theme.Colors.TEXT_SECONDARY,
                    font_family=Theme.Chart.FONT_FAMILY,
                ),
            ),
            tooltip_opts=TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
        )
