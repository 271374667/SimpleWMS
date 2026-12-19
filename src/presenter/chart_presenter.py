import loguru

from src.common.plugins.plugin_manager import ChartPluginManager
from src.model.chart_model import ChartModel
from src.view.chart_view import ChartView


class ChartPresenter:
    """图表页面交互协调器，负责插件初始化与图表 HTML 渲染。"""

    def __init__(self) -> None:
        self._view: ChartView = ChartView()
        self._model: ChartModel = ChartModel()
        self._chart_plugin_manager: ChartPluginManager = ChartPluginManager()
        loguru.logger.debug(
            f"当前启用插件:{self._chart_plugin_manager.get_all_plugins()}"
        )

        # 初始化插件
        self._init_plugins()
        self._connect_signal()

    def get_view(self) -> ChartView:
        """获取图表页面视图。"""
        return self._view

    def get_model(self) -> ChartModel:
        """获取图表页面模型。"""
        return self._model

    def _init_plugins(self) -> None:
        """初始化插件下拉框、图表下拉框与描述文本。"""
        plugins = self._chart_plugin_manager.get_all_plugins()
        for plugin in plugins.values():
            self._view.get_plugin_select_comboBox().addItem(
                plugin.plugin_name, plugin.plugin_name
            )

            # 设置每一个图表
            for each in plugin.chart_list:
                self._view.get_chart_select_comboBox().addItem(each.chart_title)

        if len(plugins) == 0:
            self._view.show_error_infobar(
                "插件初始化失败", "插件初始化失败,没有获取到任何插件"
            )
            return

        ui = self.get_view()
        combox_box = ui.get_plugin_select_comboBox()
        current_plugin = self._chart_plugin_manager.get_plugin_by_name(
            combox_box.currentText()
        )
        if not current_plugin:
            self.get_view().show_error_infobar(
                "插件初始化失败", f"插件{combox_box.currentText()}初始化失败"
            )
            return

        # 设置描述
        ui.get_description_label().setText(current_plugin.get_description())

        # 视图已经可见时立即渲染；否则等待首次显示信号，避免在隐藏状态下加载出现黑屏或闪烁
        if self._view.isVisible():
            self._render_current_chart()

    def _mode_select_changed(self) -> None:
        """统计模式切换时重建图表样式下拉框并刷新描述。"""
        ui = self.get_view()
        chart_combox_box = ui.get_chart_select_comboBox()
        # 清空之前所有的内容,然后将新的内容添加进去
        chart_combox_box.clear()
        current_plugin = self._chart_plugin_manager.get_plugin_by_name(
            ui.get_plugin_select_comboBox().currentText()
        )
        if not current_plugin:
            self.get_view().show_error_infobar(
                "插件初始化失败",
                f"插件{ui.get_plugin_select_comboBox().currentText()}初始化失败",
            )
            return

        for each in current_plugin.chart_list:
            chart_combox_box.addItem(each.chart_title)

        ui.get_description_label().setText(current_plugin.get_description())

    def _render_current_chart(self) -> None:
        """按当前下拉框选择与最多显示数量渲染图表。"""
        ui = self.get_view()
        plugin_name = ui.get_plugin_select_comboBox().currentText()
        current_plugin = self._chart_plugin_manager.get_plugin_by_name(plugin_name)
        if not current_plugin:
            ui.show_error_infobar("插件初始化失败", f"插件{plugin_name}初始化失败", 10)
            return

        # 设置描述
        ui.get_description_label().setText(current_plugin.get_description())

        # 设置图表
        current_chart_index = ui.get_chart_select_comboBox().currentIndex()
        max_display_count = ui.get_max_display_count_spin_box().value()
        html = current_plugin.get_html(current_chart_index, max_display_count)
        if html is not None:
            ui.get_web_view().setHtml(html)

    def _submit(self) -> None:
        """点击绘制按钮时更新图表。"""
        self._render_current_chart()

    def _connect_signal(self) -> None:
        """绑定页面控件信号。"""
        self._view.get_submit_button().clicked.connect(self._submit)
        self._view.get_plugin_select_comboBox().currentIndexChanged.connect(
            self._mode_select_changed
        )
        self._view.first_shown.connect(self._render_current_chart)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    presenter = ChartPresenter()
    presenter.get_view().show()
    app.exec()
