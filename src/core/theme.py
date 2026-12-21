"""SimpleWMS 的 Fluent 2 全局设计规范。

本模块是界面字体、控件间距、图表尺寸与颜色令牌的唯一真源。
界面、组件和图表统一从 :class:`Theme` 读取数值，不再在业务代码里硬编码样式常量。
"""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication
from pyecharts.globals import ThemeType
from qfluentwidgets import Theme as FluentTheme
from qfluentwidgets import setFontFamilies, setTheme, setThemeColor


class Theme:
    """全局 Fluent 2 设计规范门面。

    所有设计令牌都按类别挂在 :class:`Theme` 的嵌套类下，
    通过 ``Theme.Typography`` / ``Theme.Spacing`` / ``Theme.Colors`` / ``Theme.Chart`` 访问。

    Example:
        >>> from src.core.theme import Theme
        >>> Theme.apply(app)
        >>> font = Theme.Typography.font(size=Theme.Typography.BODY)
    """

    class Typography:
        """Fluent 2 字体层级规范。

        字号单位为像素（与 qfluentwidgets 的 ``getFont`` 保持一致）。
        """

        FONT_FAMILIES: tuple[str, ...] = (
            "Segoe UI Variable Text",
            "Segoe UI",
            "Microsoft YaHei UI",
            "Microsoft YaHei",
        )

        CAPTION: int = 12
        BODY: int = 14
        BODY_LARGE: int = 16
        SUBTITLE: int = 20
        TITLE: int = 28
        TITLE_LARGE: int = 40
        DISPLAY: int = 68

        # Fluent 2 标准行高（单位 px），用于与图标尺寸配对
        CAPTION_LINE_HEIGHT: int = 16
        BODY_LINE_HEIGHT: int = 20
        BODY_LARGE_LINE_HEIGHT: int = 22
        SUBTITLE_LINE_HEIGHT: int = 26
        TITLE_LINE_HEIGHT: int = 36
        TITLE_LARGE_LINE_HEIGHT: int = 52
        DISPLAY_LINE_HEIGHT: int = 92

        WEIGHT_REGULAR: QFont.Weight = QFont.Weight.Normal
        WEIGHT_MEDIUM: QFont.Weight = QFont.Weight.Medium
        WEIGHT_SEMIBOLD: QFont.Weight = QFont.Weight.DemiBold

        @classmethod
        def font(
            cls,
            size: int = BODY,
            weight: QFont.Weight = QFont.Weight.Normal,
        ) -> QFont:
            """创建符合 Fluent 2 字体家族的 ``QFont``。

            Args:
                size: 字体像素大小，默认使用正文字号。
                weight: 字重，默认使用常规字重。

            Returns:
                已设置字体家族、字号与字重的字体对象。
            """
            font = QFont()
            font.setFamilies(list(cls.FONT_FAMILIES))
            font.setPixelSize(size)
            font.setWeight(weight)
            return font

    class Spacing:
        """Fluent 2 间距阶梯（单位 px，基于 4px 步进）。"""

        NONE: int = 0
        XXS: int = 2
        XS: int = 4
        S_NUDGE: int = 6
        S: int = 8
        M_NUDGE: int = 10
        M: int = 12
        L: int = 16
        XL: int = 20
        XXL: int = 24
        XXXL: int = 32

        # 语义化别名：页面/卡片默认内边距与布局间隔使用 Fluent 2 的 L(16px)
        PAGE: int = 16
        CARD: int = 16
        LAYOUT: int = 16

    class Layout:
        """页面主要布局尺寸令牌（单位 px）。"""

        # 入库/出库/退货左侧操作面板统一宽度，与出库页面原宽度保持一致
        OPERATION_PANEL_WIDTH: int = 394

    class Icon:
        """Fluent 2 图标尺寸规范。

        Fluent 2 要求图标尺寸与配对文本的行高一致，且图标资产只使用标准尺寸档位
        （16 / 20 / 24 / 28 / 32 / 48）。下面的语义尺寸按 Typography 的对应行高
        映射到最近的标准档位（距离相同时取较大档）。
        """

        STANDARD_SIZES: tuple[int, ...] = (16, 20, 24, 28, 32, 48)
        XS: int = 16
        S: int = 20
        M: int = 24
        L: int = 28
        XL: int = 32
        XXL: int = 48

        # 与文字层级配对的行内图标尺寸
        CAPTION: int = 16
        BODY: int = 20
        BODY_LARGE: int = 24
        SUBTITLE: int = 28
        TITLE: int = 32
        TITLE_LARGE: int = 48
        DISPLAY: int = 48

        # 最常用的行内图标尺寸：对应 Body 行高 20px
        INLINE: int = 20

    class Radius:
        """Fluent 2 圆角规范（单位 px）。"""

        NONE: int = 0
        SMALL: int = 4
        MEDIUM: int = 8
        LARGE: int = 12

    class Colors:
        """Fluent 2 亮色主题色板。"""

        BRAND: str = "#0f6cbd"
        BRAND_HOVER: str = "#115ea3"
        BRAND_PRESSED: str = "#0c3b5e"
        ON_BRAND: str = "#ffffff"

        BACKGROUND_CANVAS: str = "#fcfcfc"
        BACKGROUND_SURFACE: str = "#ffffff"
        BACKGROUND_SUBTLE: str = "#f5f5f5"

        TEXT_PRIMARY: str = "#242424"
        TEXT_SECONDARY: str = "#424242"
        TEXT_TERTIARY: str = "#616161"
        TEXT_DISABLED: str = "#bdbdbd"

        BORDER: str = "#d1d1d1"
        BORDER_SUBTLE: str = "#e0e0e0"

        SUCCESS: str = "#107c10"
        WARNING: str = "#f7630c"
        ERROR: str = "#c50f1f"
        INFO: str = "#0f6cbd"

        SPLASH_TEXT: str = "#add8ff"

    class Chart:
        """图表统一尺寸、字体与主题令牌（供 pyecharts 与无数据页共用）。"""

        WIDTH: str = "100%"
        HEIGHT: str = "440px"
        ECHARTS_THEME: ThemeType = ThemeType.WALDEN
        BACKGROUND: str = "rgba(0,0,0,0)"

        FONT_FAMILY: str = (
            '"Segoe UI Variable Text", "Segoe UI", '
            '"Microsoft YaHei UI", "Microsoft YaHei", sans-serif'
        )
        TITLE_SIZE: int = 18
        SUBTITLE_SIZE: int = 12
        LABEL_SIZE: int = 16
        LINE_HEIGHT: int = 22
        ITEM_LINE_HEIGHT: int = 33
        EMPTY_TEXT_SIZE: int = 20

    @classmethod
    def background_style(cls) -> str:
        """返回统一的窗口/页面背景样式表。

        Returns:
            仅设置背景色的 QSS 字符串。
        """
        return f"background-color: {cls.Colors.BACKGROUND_CANVAS}"

    @classmethod
    def apply(cls, app: QApplication) -> None:
        """将 Fluent 2 主题、品牌色与全局字体应用到应用实例。

        Args:
            app: 已创建的 ``QApplication`` 实例。

        Raises:
            RuntimeError: 传入的 ``app`` 为空。
        """
        if app is None:
            raise RuntimeError("应用主题前必须已创建 QApplication 实例")
        setTheme(FluentTheme.LIGHT)
        setThemeColor(cls.Colors.BRAND)
        setFontFamilies(list(cls.Typography.FONT_FAMILIES))
        if isinstance(app, QApplication):
            app.setFont(cls.Typography.font())
