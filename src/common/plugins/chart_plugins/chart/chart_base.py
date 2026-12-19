from typing import Optional

from PySide6.QtCore import QObject
from pyecharts.charts.chart import Chart
from pyecharts.options import TextStyleOpts

from src.core.constant import CHART_MAX_DISPLAY_COUNT, CHART_MIN_DISPLAY_COUNT
from src.core.theme import Theme


class ChartBase:
    """图表数据处理的公共基类，未来可能会接入其他的绘图三方库。"""

    OTHER_ITEM_LABEL: str = "其他"

    @staticmethod
    def aggregate_top_n(
        data: list[tuple[str, int]],
        max_items: Optional[int],
        other_label: str = OTHER_ITEM_LABEL,
    ) -> list[tuple[str, int]]:
        """保留数量最多的前 N 项，其余项合并为「其他」。

        Args:
            data: 原始的 ``(名称, 数量)`` 列表，元素总数可多于上限。
            max_items: 最多展示的条目数量；为 ``None`` 时不做聚合。
            other_label: 合并其余条目时使用的标签。

        Returns:
            聚合后的 ``(名称, 数量)`` 列表；未超过上限时保持原顺序返回副本。

        Raises:
            ValueError: ``max_items`` 不在允许的 1~50 范围内。
        """
        if max_items is None:
            return list(data)
        if not CHART_MIN_DISPLAY_COUNT <= max_items <= CHART_MAX_DISPLAY_COUNT:
            raise ValueError(
                f"最多显示数量必须在 {CHART_MIN_DISPLAY_COUNT}~"
                f"{CHART_MAX_DISPLAY_COUNT} 之间，当前值为 {max_items}"
            )
        if len(data) <= max_items:
            return list(data)

        sorted_data = sorted(data, key=lambda item: item[1], reverse=True)
        top_items = sorted_data[:max_items]
        other_total = sum(count for _, count in sorted_data[max_items:])
        return [*top_items, (other_label, other_total)]


class PyEChartsBase(ChartBase, QObject):
    """PyECharts的基类"""

    # 主题统一来自全局 Fluent 2 设计规范，避免各图表自行指定
    echarts_theme = Theme.Chart.ECHARTS_THEME

    @staticmethod
    def text_style(
        size: int,
        color: str,
        weight: str = "",
    ) -> TextStyleOpts:
        """创建与全局图表规范一致的文本样式。

        Args:
            size: 字体像素大小。
            color: 十六进制文本颜色。
            weight: 可选字重字符串，默认跟随主题。

        Returns:
            配置了字体家族、字号、颜色与字重的 pyecharts 文本样式。
        """
        return TextStyleOpts(
            font_family=Theme.Chart.FONT_FAMILY,
            font_size=size,
            color=color,
            font_weight=weight or None,
        )

    def get_chart(self) -> Chart:
        """获取图标,之后可以调用图表的render方法进行渲染"""
        ...

    def render_html(self) -> str:
        """渲染为可嵌入 WebView 的 HTML 页面。

        注入页面样式去除默认 body 边距并禁止滚动条，同时让图表容器占满
        WebView 高度，避免页面出现滚动条并在缩放窗口时自适应。

        Returns:
            完整的 HTML 字符串。
        """
        html = self.get_chart().render_embed()
        page_style = (
            "<style>"
            "html, body { width: 100%; height: 100%; margin: 0; padding: 0; "
            "overflow: hidden; background: transparent; }"
            ".chart-container { width: 100% !important; height: 100% !important; }"
            "</style>"
        )
        return html.replace("</head>", f"{page_style}</head>", 1)


NoContentHTML = f"""
<!DOCTYPE html>
<html lang="zh-CN">

<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>无数据提示</title>
  <style>
    * {{
      margin: 0;
      padding: 0;
    }}

    section {{
      width: 100%;
      height: 100vh;
      display: flex;
      justify-content: center;
      align-items: center;
    }}

    .message {{
      color: {Theme.Colors.TEXT_PRIMARY};
      font-family: {Theme.Chart.FONT_FAMILY};
      font-size: {Theme.Chart.EMPTY_TEXT_SIZE}px;
    }}
  </style>
</head>

<body>
  <section>
    <div class="message">当前图表没有任何数据</div>

  </section>
</body>

</html>
"""
