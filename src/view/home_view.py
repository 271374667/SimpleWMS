from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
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

    # 页面加载完成后等待首帧渲染的超时时间（毫秒），超时后强制揭开遮挡遮罩
    REVEAL_TIMEOUT_MS: int = 1200

    ui: Ui_Form
    _total_inbound_value_label: QLabel
    _current_inventory_value_label: QLabel
    _monthly_inbound_value_label: QLabel
    _monthly_outbound_value_label: QLabel
    _brand_chart_title_label: QLabel
    _brand_chart_view: FramelessWebEngineView
    _render_mask: QWidget | None
    _is_page_loaded: bool
    _is_waiting_for_frame: bool
    _ready_token: str
    _token_seq: int
    _ready_timer: QTimer | None
    _last_chart_html: str | None

    def __init__(self, parent: QWidget | None = None) -> None:
        """创建首页视图。

        Args:
            parent: 可选的父控件。
        """
        super().__init__(parent=parent)
        self._render_mask = None
        self._is_page_loaded = False
        self._is_waiting_for_frame = False
        self._ready_token = ""
        self._token_seq = 0
        self._ready_timer = None
        self._last_chart_html = None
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
        if html == self._last_chart_html:
            return
        self._last_chart_html = html
        self._prepare_render_mask()
        self._brand_chart_view.setHtml(html)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """跟随 WebView 尺寸变化同步遮罩几何尺寸。

        Args:
            watched: 触发事件的对象。
            event: Qt 事件对象。

        Returns:
            是否拦截事件，默认交由基类处理。
        """
        if watched is self._brand_chart_view and event.type() == QEvent.Type.Resize:
            self._sync_render_mask_geometry()
        return super().eventFilter(watched, event)

    def showEvent(self, event: QShowEvent) -> None:
        """页面显示时同步遮罩、刷新概览数据并在需要时等待首帧渲染。

        Args:
            event: Qt 显示事件。
        """
        super().showEvent(event)
        self._sync_render_mask_geometry()
        QTimer.singleShot(0, self._sync_render_mask_geometry)
        self.home_page_shown.emit()
        if (
            self._is_page_loaded
            and self._render_mask is not None
            and not self._render_mask.isHidden()
        ):
            self._request_frame_ready()

    def _initialize_render_mask(self) -> None:
        """在图表 WebView 上创建首帧遮罩并监听加载与尺寸事件。"""
        web_view = self._brand_chart_view
        # WebEngine 首次显示时会先绘制黑色表面，完成首帧后才呈现页面内容。
        # 用画布色遮罩覆盖到页面真正完成首帧渲染后再移开，避免切换页面或刷新图表时闪烁。
        mask = QWidget(web_view)
        mask.setObjectName("homeChartRenderMask")
        mask.setStyleSheet(f"background-color: {Theme.Colors.BACKGROUND_CANVAS};")
        mask.setGeometry(web_view.rect())
        mask.raise_()
        mask.show()
        self._render_mask = mask

        self._ready_timer = QTimer(self)
        self._ready_timer.setSingleShot(True)
        self._ready_timer.timeout.connect(self._reveal_web_view)

        web_view.loadStarted.connect(self._on_load_started)
        web_view.loadFinished.connect(self._on_load_finished)
        web_view.titleChanged.connect(self._on_title_changed)
        web_view.installEventFilter(self)

    def _prepare_render_mask(self) -> None:
        """在开始加载新图表前重置首帧等待状态并显示遮罩。"""
        self._is_page_loaded = False
        self._is_waiting_for_frame = False
        if self._ready_timer is not None:
            self._ready_timer.stop()
        if self._render_mask is None:
            return
        self._sync_render_mask_geometry()
        self._render_mask.show()
        self._render_mask.raise_()

    def _sync_render_mask_geometry(self) -> None:
        """让遮罩始终覆盖整个 WebView。"""
        if self._render_mask is None:
            return
        self._render_mask.setGeometry(self._brand_chart_view.rect())
        self._render_mask.raise_()

    def _on_load_started(self) -> None:
        """页面开始加载时重置首帧等待状态。"""
        self._is_page_loaded = False
        self._is_waiting_for_frame = False
        if self._ready_timer is not None:
            self._ready_timer.stop()

    def _on_load_finished(self, is_ok: bool) -> None:
        """页面加载完成后，在页面可见且遮罩未揭开时等待首帧渲染。

        Args:
            is_ok: 页面是否加载成功。
        """
        self._is_page_loaded = is_ok
        if self._render_mask is None or self._render_mask.isHidden():
            return
        if not self.isVisible():
            return
        if is_ok:
            self._request_frame_ready()
        else:
            self._reveal_web_view()

    def _request_frame_ready(self) -> None:
        """通过连续两帧 requestAnimationFrame 确认首帧已真正绘制。"""
        if self._is_waiting_for_frame or not self.isVisible():
            return
        if self._render_mask is None or self._render_mask.isHidden():
            return
        self._is_waiting_for_frame = True
        self._token_seq += 1
        self._ready_token = f"home-chart-ready-{self._token_seq}"
        self._sync_render_mask_geometry()
        if self._ready_timer is not None:
            self._ready_timer.start(self.REVEAL_TIMEOUT_MS)
        script = (
            "(function(){"
            "requestAnimationFrame(function(){"
            "requestAnimationFrame(function(){"
            f"document.title='{self._ready_token}';"
            "});"
            "});"
            "})();"
        )
        self._brand_chart_view.page().runJavaScript(script)

    def _on_title_changed(self, title: str) -> None:
        """收到首帧完成标记后移开遮罩。

        Args:
            title: WebView 页面标题。
        """
        if title == self._ready_token and self._is_waiting_for_frame:
            self._reveal_web_view()

    def _reveal_web_view(self) -> None:
        """隐藏遮罩，显示 WebView 已渲染好的画面。"""
        self._is_waiting_for_frame = False
        if self._ready_timer is not None:
            self._ready_timer.stop()
        if self._render_mask is not None:
            self._render_mask.hide()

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
        self._initialize_render_mask()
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
