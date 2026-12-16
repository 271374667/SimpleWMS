from PySide6.QtCore import QObject
from pyecharts.charts.chart import Chart
from pyecharts.options import TextStyleOpts

from src.core.theme import Theme


class ChartBase:
    """未来可能会接入其他的绘图三方库"""

    ...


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
