from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QShowEvent
from PySide6.QtWidgets import QApplication, QWidget
from qfluentwidgets.components import (
    ComboBox,
    PrimaryPushButton,
    SpinBox,
    StrongBodyLabel,
    ToolTipFilter,
)
from qframelesswindow.webengine import FramelessWebEngineView

from src.core.constant import (
    CHART_DEFAULT_DISPLAY_COUNT,
    CHART_MAX_DISPLAY_COUNT,
    CHART_MIN_DISPLAY_COUNT,
)
from src.core.theme import Theme
from src.interface.Ui_chart_page import Ui_Form
from src.view.message_base_view import MessageBaseView


class ChartView(MessageBaseView):
    """图表页面视图，负责选择统计模式、图表样式与最多显示数量。"""

    first_shown = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._is_first_shown: bool = False
        self.ui = Ui_Form()
        self.ui.setupUi(self)
        self.setWindowTitle("图表")
        self.setObjectName("chart_view")
        self.initialize()

    def get_plugin_select_comboBox(self) -> ComboBox:
        """获取统计模式下拉框。"""
        return self.ui.ComboBox

    def get_chart_select_comboBox(self) -> ComboBox:
        """获取图表样式下拉框。"""
        return self.ui.ComboBox_2

    def get_description_label(self) -> StrongBodyLabel:
        """获取当前模式描述标签。"""
        return self.ui.StrongBodyLabel

    def get_submit_button(self) -> PrimaryPushButton:
        """获取绘制图表按钮。"""
        return self.ui.PrimaryPushButton

    def get_web_view(self) -> FramelessWebEngineView:
        """获取用于渲染图表的 WebView。"""
        return self.ui.widget_2

    def get_max_display_count_spin_box(self) -> SpinBox:
        """获取最多显示数量的数字框。"""
        return self.ui.maxDisplayCountSpinBox

    def initialize(self) -> None:
        """初始化数量上限数字框与 WebView 背景色。"""
        spin_box = self.get_max_display_count_spin_box()
        spin_box.setRange(CHART_MIN_DISPLAY_COUNT, CHART_MAX_DISPLAY_COUNT)
        spin_box.setValue(CHART_DEFAULT_DISPLAY_COUNT)

        web_view = self.get_web_view()
        web_view.page().setBackgroundColor(QColor(Theme.Colors.BACKGROUND_CANVAS))
        web_view.setStyleSheet(f"background-color: {Theme.Colors.BACKGROUND_CANVAS};")

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))

    def showEvent(self, event: QShowEvent) -> None:
        """首次显示时发出信号，由 Presenter 延迟渲染初始图表。

        Args:
            event: Qt 显示事件。
        """
        super().showEvent(event)
        if not self._is_first_shown:
            self._is_first_shown = True
            self.first_shown.emit()


if __name__ == "__main__":
    app = QApplication([])
    retrieval_view = ChartView()
    retrieval_view.show()
    app.exec()
