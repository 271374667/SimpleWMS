from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets.components import ElevatedCardWidget, TitleLabel, ToolButton
from qframelesswindow.webengine import FramelessWebEngineView

from src.core.theme import Theme
from src.interface.Ui_home_page import Ui_Form
from src.view.message_base_view import MessageBaseView


class HomeView(MessageBaseView):
    """展示库存经营概览与可展开的数据明细。"""

    home_page_shown = Signal()

    ui: Ui_Form
    _total_inbound_value_label: QLabel
    _current_inventory_value_label: QLabel
    _monthly_inbound_value_label: QLabel
    _monthly_outbound_value_label: QLabel
    _brand_chart_title_label: QLabel
    _brand_chart_view: FramelessWebEngineView

    def __init__(self, parent: QWidget | None = None) -> None:
        """创建首页视图。

        Args:
            parent: 可选的父控件。
        """
        super().__init__(parent=parent)
        self.ui = Ui_Form()
        self.ui.setupUi(self)

        self.setWindowTitle("经营概览")
        self.setObjectName("HomePage")
        self.ui.LargeTitleLabel.setText("经营概览")
        self.ui.BodyLabel_7.setText("库存与本月进出库数据一目了然，向下可查看详细信息")
        self._create_overview_panel()

    def set_overview_values(
        self,
        total_inbound: int,
        current_inventory: int,
        monthly_inbound: int,
        monthly_outbound: int,
    ) -> None:
        """更新首页四项关键数量。

        Args:
            total_inbound: 累计入库件数。
            current_inventory: 当前库存件数。
            monthly_inbound: 本月入库件数。
            monthly_outbound: 本月出库件数。
        """
        self._total_inbound_value_label.setText(f"{total_inbound:,} 件")
        self._current_inventory_value_label.setText(f"{current_inventory:,} 件")
        self._monthly_inbound_value_label.setText(f"{monthly_inbound:,} 件")
        self._monthly_outbound_value_label.setText(f"{monthly_outbound:,} 件")

    def get_total_inbound_value_label(self) -> QLabel:
        """获取累计入库数量标签。

        Returns:
            累计入库数量标签。
        """
        return self._total_inbound_value_label

    def get_current_inventory_value_label(self) -> QLabel:
        """获取当前库存数量标签。

        Returns:
            当前库存数量标签。
        """
        return self._current_inventory_value_label

    def get_monthly_inbound_value_label(self) -> QLabel:
        """获取本月入库数量标签。

        Returns:
            本月入库数量标签。
        """
        return self._monthly_inbound_value_label

    def get_monthly_outbound_value_label(self) -> QLabel:
        """获取本月出库数量标签。

        Returns:
            本月出库数量标签。
        """
        return self._monthly_outbound_value_label

    def get_brand_chart_title_label(self) -> QLabel:
        """获取品牌排行图表标题。

        Returns:
            品牌排行图表标题标签。
        """
        return self._brand_chart_title_label

    def get_brand_chart_view(self) -> FramelessWebEngineView:
        """获取首页品牌出库柱状图 WebView。

        Returns:
            首页品牌出库柱状图的 WebView。
        """
        return self._brand_chart_view

    def set_brand_retrieval_chart(self, html: str, display_count: int) -> None:
        """更新本月出库品牌排行图表。

        Args:
            html: 图表 HTML 页面。
            display_count: 图表展示的品牌数量。
        """
        self._brand_chart_title_label.setText(f"本月出库品牌 TOP {display_count}")
        self._brand_chart_view.setHtml(html)

    def showEvent(self, event: QShowEvent) -> None:
        """页面显示时通知 Presenter 刷新概览数据。"""
        super().showEvent(event)
        self.home_page_shown.emit()

    def _create_overview_panel(self) -> None:
        panel = QWidget(self.ui.scrollAreaWidgetContents)
        panel.setObjectName("homeOverviewPanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(Theme.Spacing.L)

        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(Theme.Spacing.M)
        total_inbound_card, self._total_inbound_value_label = self._create_metric_card(
            panel, "累计入库"
        )
        current_inventory_card, self._current_inventory_value_label = (
            self._create_metric_card(panel, "当前库存")
        )
        monthly_inbound_card, self._monthly_inbound_value_label = (
            self._create_metric_card(panel, "本月入库")
        )
        monthly_outbound_card, self._monthly_outbound_value_label = (
            self._create_metric_card(panel, "本月出库")
        )
        metrics_layout.addWidget(total_inbound_card, 1)
        metrics_layout.addWidget(current_inventory_card, 1)
        metrics_layout.addWidget(monthly_inbound_card, 1)
        metrics_layout.addWidget(monthly_outbound_card, 1)
        panel_layout.addLayout(metrics_layout)

        chart_card = ElevatedCardWidget(panel)
        chart_card.setObjectName("homeBrandRetrievalChartCard")
        chart_card.setBorderRadius(10)
        chart_card_layout = QVBoxLayout(chart_card)
        chart_card_layout.setContentsMargins(
            Theme.Spacing.CARD,
            Theme.Spacing.CARD,
            Theme.Spacing.CARD,
            Theme.Spacing.M,
        )
        chart_card_layout.setSpacing(Theme.Spacing.S)

        self._brand_chart_title_label = QLabel("本月出库品牌 TOP 5", chart_card)
        self._brand_chart_title_label.setFont(
            Theme.Typography.font(
                Theme.Typography.SUBTITLE,
                Theme.Typography.WEIGHT_SEMIBOLD,
            )
        )
        self._brand_chart_title_label.setStyleSheet(
            f"color: {Theme.Colors.TEXT_PRIMARY};"
        )
        chart_card_layout.addWidget(self._brand_chart_title_label)

        chart_description = QLabel("按出库件数从高到低排列", chart_card)
        chart_description.setFont(Theme.Typography.font())
        chart_description.setStyleSheet(f"color: {Theme.Colors.TEXT_SECONDARY};")
        chart_card_layout.addWidget(chart_description)

        self._brand_chart_view = FramelessWebEngineView(chart_card)
        self._brand_chart_view.setMinimumHeight(350)
        self._brand_chart_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._brand_chart_view.page().setBackgroundColor(
            QColor(Theme.Colors.BACKGROUND_CANVAS)
        )
        self._brand_chart_view.setStyleSheet(
            f"background-color: {Theme.Colors.BACKGROUND_CANVAS};"
        )
        chart_card_layout.addWidget(self._brand_chart_view)
        panel_layout.addWidget(chart_card)

        self.ui.verticalLayout_48.insertWidget(1, panel)

    def _create_metric_card(
        self, parent: QWidget, title: str
    ) -> tuple[ElevatedCardWidget, QLabel]:
        card = ElevatedCardWidget(parent)
        card.setObjectName(f"homeMetricCard_{title}")
        card.setBorderRadius(10)
        card.setMinimumHeight(112)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(
            Theme.Spacing.CARD,
            Theme.Spacing.M,
            Theme.Spacing.CARD,
            Theme.Spacing.M,
        )
        card_layout.setSpacing(Theme.Spacing.S)

        title_label = QLabel(title, card)
        title_label.setFont(Theme.Typography.font())
        title_label.setStyleSheet(f"color: {Theme.Colors.TEXT_SECONDARY};")
        card_layout.addWidget(title_label)

        value_label = QLabel("0 件", card)
        value_label.setFont(
            Theme.Typography.font(
                Theme.Typography.TITLE,
                Theme.Typography.WEIGHT_SEMIBOLD,
            )
        )
        value_label.setStyleSheet(f"color: {Theme.Colors.BRAND};")
        value_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        card_layout.addWidget(value_label)
        return card, value_label

    def get_current_batch_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_5

    def get_current_batch_label(self) -> TitleLabel:
        return self.ui.TitleLabel_5

    def get_all_batch_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_20

    def get_all_batch_label(self) -> TitleLabel:
        return self.ui.TitleLabel_20

    def get_current_wave_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_6

    def get_current_wave_label(self) -> TitleLabel:
        return self.ui.TitleLabel_6

    def get_all_wave_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_21

    def get_all_wave_label(self) -> TitleLabel:
        return self.ui.TitleLabel_21

    def get_current_item_quantity_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget

    def get_current_item_quantity_label(self) -> TitleLabel:
        return self.ui.TitleLabel

    def get_all_item_quantity_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_7

    def get_all_item_quantity_label(self) -> TitleLabel:
        return self.ui.TitleLabel_7

    def get_current_money_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_4

    def get_current_money_label(self) -> TitleLabel:
        return self.ui.TitleLabel_4

    def get_all_money_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_8

    def get_all_money_label(self) -> TitleLabel:
        return self.ui.TitleLabel_8

    def get_current_storage_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_2

    def get_current_storage_label(self) -> TitleLabel:
        return self.ui.TitleLabel_2

    def get_all_storage_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_9

    def get_all_storage_label(self) -> TitleLabel:
        return self.ui.TitleLabel_9

    def get_current_retrieval_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_3

    def get_current_retrieval_label(self) -> TitleLabel:
        return self.ui.TitleLabel_3

    def get_all_retrieval_card(self) -> ElevatedCardWidget:
        return self.ui.ElevatedCardWidget_19

    def get_all_retrieval_label(self) -> TitleLabel:
        return self.ui.TitleLabel_19

    def get_flush_tool_button(self) -> ToolButton:
        return self.ui.ToolButton


if __name__ == "__main__":
    app = QApplication([])
    window = HomeView()
    window.show()
    app.exec()
