from PySide6.QtCore import QEvent, QObject, QTimer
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

    # 页面加载完成后等待首帧渲染的超时时间（毫秒），超时后强制揭开遮挡遮罩
    REVEAL_TIMEOUT_MS: int = 1200

    def __init__(self) -> None:
        super().__init__()
        self._render_mask: QWidget | None = None
        self._is_page_loaded: bool = False
        self._is_waiting_for_frame: bool = False
        self._ready_token: str = ""
        self._token_seq: int = 0
        self._ready_timer: QTimer | None = None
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
        """初始化数量上限数字框、WebView 背景色与首帧渲染遮罩。"""
        spin_box = self.get_max_display_count_spin_box()
        spin_box.setRange(CHART_MIN_DISPLAY_COUNT, CHART_MAX_DISPLAY_COUNT)
        spin_box.setValue(CHART_DEFAULT_DISPLAY_COUNT)

        web_view = self.get_web_view()
        web_view.page().setBackgroundColor(QColor(Theme.Colors.BACKGROUND_CANVAS))
        web_view.setStyleSheet(f"background-color: {Theme.Colors.BACKGROUND_CANVAS};")

        # WebEngine 首次显示时会先绘制黑色表面，完成首帧后才呈现页面内容。
        # 用画布色遮罩覆盖到页面真正完成首帧渲染后再移开，避免首次切换到图表页闪黑屏。
        mask = QWidget(web_view)
        mask.setObjectName("chartRenderMask")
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

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))
        # 最后安装本视图的事件过滤器，确保先于 ToolTipFilter 收到 WebView 的尺寸事件
        web_view.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """跟随 WebView 尺寸变化同步遮罩几何尺寸。

        Args:
            watched: 触发事件的对象。
            event: Qt 事件对象。

        Returns:
            是否拦截事件，默认交由基类处理。
        """
        if watched is self.get_web_view() and event.type() == QEvent.Type.Resize:
            self._sync_render_mask_geometry()
        return super().eventFilter(watched, event)

    def showEvent(self, event: QShowEvent) -> None:
        """页面每次显示时盖上遮罩，并在页面已加载时等待首帧渲染完成。

        WebEngine 从隐藏状态恢复显示时也会先绘制黑色表面，
        因此每次切回图表页都要重新盖遮罩等待首帧绘制。

        Args:
            event: Qt 显示事件。
        """
        super().showEvent(event)
        self._sync_render_mask_geometry()
        QTimer.singleShot(0, self._sync_render_mask_geometry)
        if self._render_mask is not None:
            self._render_mask.show()
            self._render_mask.raise_()
        if self._is_page_loaded:
            self._request_frame_ready()

    def set_chart_html(self, html: str) -> None:
        """加载新的图表页面并立即盖上遮罩等待首帧渲染。

        Args:
            html: 图表 HTML 页面。
        """
        self._prepare_render_mask()
        self.get_web_view().setHtml(html)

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
        self._render_mask.setGeometry(self.get_web_view().rect())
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
        self._ready_token = f"chart-ready-{self._token_seq}"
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
        self.get_web_view().page().runJavaScript(script)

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


if __name__ == "__main__":
    app = QApplication([])
    retrieval_view = ChartView()
    retrieval_view.show()
    app.exec()
