from typing import Optional

import loguru
from PySide6.QtWidgets import QApplication, QFileDialog, QVBoxLayout
from qfluentwidgets.components import ComboBox
from qthreadwithreturn import QThreadWithReturn

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.core.constant import MAX_TABLE_QUERY_OFFSET
from src.common.plugins.plugin_base import DataQueryOutcome, DatabasePluginBase
from src.common.plugins.plugin_manager import DatabasePluginManager
from src.model.database_model import DatabaseModel
from src.utils.audio_service import AudioService
from src.utils.background_task_control import BackgroundTaskControl
from src.utils.excel_handler import ExcelHandler
from src.view.database_view import DatabaseView
from src.view.ean13_range_dialog import Ean13RangeDialog
from src.core.theme import Theme


class DatabasePresenter:
    def __init__(self):
        self._view = DatabaseView()
        self._model = DatabaseModel()
        self._database_plugin_manager = DatabasePluginManager()
        self._excel_handler = ExcelHandler()
        self._run_in_thread: QThreadWithReturn | None = None
        self._query_thread: QThreadWithReturn | None = None
        self._query_generation: int = 0
        self._range_dialog: Ean13RangeDialog | None = None
        loguru.logger.debug(
            f"当前启用插件:{self._database_plugin_manager.get_all_plugins()}"
        )

        # 初始化插件
        self._init_plugins()
        self._connect_signal()
        # 进入页面后自动执行一次查询
        self._submit()

    def get_view(self):
        return self._view

    def get_model(self):
        return self._model

    def has_running_background_tasks(self) -> bool:
        """判断数据库查询或导出后台任务是否仍在运行。"""
        return BackgroundTaskControl.is_running(
            self._query_thread
        ) or BackgroundTaskControl.is_running(self._run_in_thread)

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止数据库页后台任务。"""
        self._query_generation += 1
        BackgroundTaskControl.stop(self._query_thread)
        BackgroundTaskControl.stop(self._run_in_thread)

    def _init_plugins(self):
        # 初始化插件
        plugins = self._database_plugin_manager.get_all_plugins()
        for plugin in plugins.values():
            self._view.get_plugin_select_comboBox().addItem(
                plugin.plugin_name, plugin.plugin_name
            )

        if len(plugins) == 0:
            self._view.show_error_infobar(
                "插件初始化失败", "插件初始化失败,没有获取到任何插件", 10
            )
            return

        ui = self.get_view()
        combox_box = ui.get_plugin_select_comboBox()
        current_plugin = self._get_current_plugin(combox_box)
        if not current_plugin:
            self.get_view().show_error_infobar(
                "插件初始化失败", f"插件{combox_box.currentText()}初始化失败", 10
            )
            return
        current_plugin.set_current_page(1)
        current_plugin.bind_query_action(self._on_plugin_query_action)

        # 设置描述
        ui.get_description_label().setText(current_plugin.get_description())
        # 设置自定义widget
        custom_widget = ui.get_custom_widget()
        inner_layout = QVBoxLayout()
        inner_layout.setSpacing(Theme.Spacing.S)
        inner_layout.addWidget(current_plugin.get_custom_widget())
        custom_widget.setLayout(inner_layout)

        # 设置表格
        self._init_table(current_plugin)
        self._update_navigation_state()

    def _plugin_changed(self) -> None:
        self._invalidate_running_query()
        ui = self.get_view()
        combox_box = ui.get_plugin_select_comboBox()
        current_plugin = self._get_current_plugin(combox_box)
        if not current_plugin:
            self.get_view().show_error_infobar(
                "插件初始化失败", f"插件{combox_box.currentText()}初始化失败", 10
            )
            return

        current_plugin.reset_view_state()
        current_plugin.bind_query_action(self._on_plugin_query_action)

        # 设置描述
        ui.get_description_label().setText(current_plugin.get_description())
        # 设置自定义widget
        custom_widget = ui.get_custom_widget()
        # 先清除之前custom_widget的所有内容
        for i in custom_widget.children():
            if i == custom_widget.layout():
                continue
            i.deleteLater()

        inner_layout = custom_widget.layout()
        inner_layout.addWidget(current_plugin.get_custom_widget())

        self._init_table(current_plugin)

        # 切换插件时重置页码、排序状态并清空分页器
        current_plugin.set_current_page(1)
        table = self.get_view().get_table()
        table.reset_current_page()
        table.reset_sort()
        table.set_total_pages(1)
        self.get_view().set_page_info(0, 1, 1)
        self._update_navigation_state()
        # 切换插件后自动执行一次查询
        self._submit()

    def _invalidate_running_query(self) -> None:
        """切换插件或视图状态时让旧查询结果失效并停止未完成查询。"""
        self._query_generation += 1
        if BackgroundTaskControl.is_running(self._query_thread):
            BackgroundTaskControl.stop(self._query_thread)
            self.get_view().finish_state_tooltip()

    def _get_current_plugin(self, combox_box: ComboBox):
        """根据下拉框的值获取当前的插件"""
        current_plugin: Optional[DatabasePluginBase] = (
            self._database_plugin_manager.get_plugin_by_name(combox_box.currentText())
        )
        return current_plugin

    def _init_table(self, current_plugin: DatabasePluginBase):
        # 设置表格
        table = self.get_view().get_table()
        table.clear()
        table.set_dataclass(current_plugin.get_table_dataclass())
        self._excel_handler.set_dataclass(current_plugin.get_table_dataclass())

    def _update_navigation_state(self) -> None:
        """根据当前插件和层级更新返回/明细操作栏。"""
        ui = self.get_view()
        current_plugin = self._get_current_plugin(ui.get_plugin_select_comboBox())
        if current_plugin is None or not current_plugin.is_hierarchical_view():
            ui.set_navigation_state(False, False, "")
            return
        is_detail = current_plugin.is_detail_level()
        if is_detail:
            context_text = current_plugin.get_breadcrumb_text()
        else:
            context_text = "双击汇总行或选中后点击“查看明细”"
        ui.set_navigation_state(True, is_detail, context_text)

    def _get_selected_row_data(self):
        """获取当前选中行对应的表格数据。"""
        table = self.get_view().get_table()
        index = table.get_table().currentIndex()
        if not index.isValid():
            return None
        data = table.get_data()
        if 0 <= index.row() < len(data):
            return data[index.row()]
        return None

    def _refresh_after_view_state_change(self) -> None:
        """层级切换后重置分页、更新表头与导航栏并重新查询。"""
        ui = self.get_view()
        current_plugin = self._get_current_plugin(ui.get_plugin_select_comboBox())
        if current_plugin is None:
            return
        self._invalidate_running_query()
        current_plugin.set_current_page(1)
        table = ui.get_table()
        table.reset_current_page()
        table.reset_sort()
        table.set_total_pages(1)
        ui.set_page_info(0, 1, 1)
        self._init_table(current_plugin)
        self._update_navigation_state()
        self._submit()

    def _on_plugin_query_action(self) -> None:
        """筛选重置或归类方式切换后回到第一页并自动查询。"""
        ui = self.get_view()
        current_plugin = self._get_current_plugin(ui.get_plugin_select_comboBox())
        if not current_plugin:
            return
        self._invalidate_running_query()
        current_plugin.set_current_page(1)
        table = ui.get_table()
        table.reset_current_page()
        table.reset_sort()
        ui.set_page_info(0, 1, 1)
        self._init_table(current_plugin)
        self._update_navigation_state()
        self._submit()

    def _on_table_double_clicked(self, index) -> None:
        """双击第一级行进入明细，或双击第二级区间行展开核对。"""
        if not index.isValid():
            return
        data = self.get_view().get_table().get_data()
        if not (0 <= index.row() < len(data)):
            return
        self._handle_row_activation(data[index.row()])

    def _handle_row_activation(self, row) -> None:
        """处理某一行的明细下钻或区间展开。"""
        ui = self.get_view()
        current_plugin = self._get_current_plugin(ui.get_plugin_select_comboBox())
        if current_plugin is None or not current_plugin.is_hierarchical_view():
            return
        if current_plugin.is_detail_level():
            selection = current_plugin.get_range_selection(row)
            if selection is not None:
                self._open_range_dialog(selection)
            return
        if current_plugin.enter_group(row):
            self._refresh_after_view_state_change()

    def _on_view_detail_clicked(self) -> None:
        """点击查看明细按钮进入所选汇总行的第二级。"""
        row = self._get_selected_row_data()
        if row is None:
            self.get_view().show_warning_infobar(
                "未选择行", "请先在汇总表中选中一行，或双击该行查看明细"
            )
            return
        self._handle_row_activation(row)

    def _on_back_clicked(self) -> None:
        """点击返回汇总按钮回到第一级。"""
        ui = self.get_view()
        current_plugin = self._get_current_plugin(ui.get_plugin_select_comboBox())
        if current_plugin is None or not current_plugin.is_hierarchical_view():
            return
        if current_plugin.back_to_summary():
            self._refresh_after_view_state_change()

    def _on_expand_range_clicked(self) -> None:
        """点击展开区间按钮打开所选区间行的逐件明细弹窗。"""
        row = self._get_selected_row_data()
        if row is None:
            self.get_view().show_warning_infobar(
                "未选择行", "请先选中一个 EAN13 区间行，或双击该行展开"
            )
            return
        self._handle_row_activation(row)

    def _open_range_dialog(self, selection) -> None:
        """打开 EAN13 区间展开核对弹窗。"""
        ui = self.get_view()
        current_plugin = self._get_current_plugin(ui.get_plugin_select_comboBox())
        if current_plugin is None:
            return
        dialog = Ean13RangeDialog(
            selection,
            lambda limit, offset, ean13_filter: current_plugin.create_range_detail_task(
                selection,
                limit=limit,
                offset=offset,
                ean13_filter=ean13_filter,
            ),
            current_plugin.per_page_count,
            parent=ui,
        )
        self._range_dialog = dialog
        dialog.exec()

    def _on_pagination_changed(self, page: int) -> None:
        """分页器页码变化时更新当前插件页码并重新查询。"""
        current_plugin = self._get_current_plugin(
            self._view.get_plugin_select_comboBox()
        )
        if not current_plugin:
            self.get_view().show_error_infobar(
                "插件初始化失败",
                f"插件{self._view.get_plugin_select_comboBox().currentText()}初始化失败",
                10,
            )
            return
        limit = current_plugin.per_page_count
        if (page - 1) * limit > MAX_TABLE_QUERY_OFFSET:
            self.get_view().show_warning_infobar(
                "已限制深分页",
                f"单次查询最多翻到第 {max(1, MAX_TABLE_QUERY_OFFSET // limit)} 页，"
                "请缩小筛选条件或使用“导出全部筛选结果”。",
                duration=8000,
                is_closable=True,
            )
            return
        current_plugin.set_current_page(page)
        self._submit()

    def _submit(self) -> None:
        """在后台线程执行当前插件的数据库查询。"""
        self._start_query(refresh_notice=False)

    def _reflesh(self) -> None:
        """刷新当前插件数据并在查询完成后提示成功。"""
        self._start_query(refresh_notice=True)

    def _start_query(self, refresh_notice: bool) -> None:
        """采集界面条件后启动后台查询并维护加载与失败状态。"""
        view = self.get_view()
        current_plugin = self._get_current_plugin(view.get_plugin_select_comboBox())
        if not current_plugin:
            view.show_error_infobar(
                "插件初始化失败",
                f"插件{view.get_plugin_select_comboBox().currentText()}初始化失败",
                10,
            )
            return
        if self.has_running_background_tasks():
            loguru.logger.info("已有数据库后台任务在运行，忽略本次查询请求")
            return

        limit = current_plugin.per_page_count
        page = current_plugin.current_page
        offset = (page - 1) * limit
        if offset > MAX_TABLE_QUERY_OFFSET:
            view.show_warning_infobar(
                "已限制深分页",
                f"单次查询最多翻到第 {max(1, MAX_TABLE_QUERY_OFFSET // limit)} 页，"
                "请缩小筛选条件或使用“导出全部筛选结果”。",
                duration=8000,
                is_closable=True,
            )
            return
        # 在主线程采集控件条件，只把纯数据库查询放进后台线程
        query_task = current_plugin.create_query_task(limit=limit, offset=offset)
        self._query_generation += 1
        generation = self._query_generation
        view.show_state_tooltip("正在查询数据...", "请稍候...")

        def run() -> DataQueryOutcome:
            return query_task()

        def finish(outcome: DataQueryOutcome) -> None:
            if generation != self._query_generation:
                return
            view.finish_state_tooltip()
            table = view.get_table()
            total_pages = max(1, outcome.total_pages)
            table.set_total_pages(total_pages)
            table.set_data(list(outcome.rows))
            table.get_table().scrollToTop()
            view.set_page_info(
                outcome.total_count, min(max(1, page), total_pages), total_pages
            )
            if refresh_notice:
                view.show_success_infobar(
                    "刷新成功", "所有的数据已经重新从数据库获取", 3000
                )

        def failed(error: Exception) -> None:
            if generation != self._query_generation:
                return
            loguru.logger.error(f"数据库查询失败:{error}")
            view.finish_state_tooltip()
            view.show_error_dialog(
                "查询失败", f"数据库查询没有完成，请稍后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finish)
        thread.add_failure_callback(failed)
        self._query_thread = thread
        thread.start()

    def _export_table(self) -> None:
        """在后台线程导出当前页表格数据到 Excel。"""
        if self.has_running_background_tasks():
            loguru.logger.info("已有数据库后台任务在运行，忽略本次导出当前页请求")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self.get_view(), "保存文件", "", "Excel Files (*.xlsx)"
        )
        if not file_path:
            return

        loguru.logger.debug(f"当前选择的文件路径为{file_path}")
        # 在主线程读取当前页数据快照，后台线程只负责写 Excel
        current_page_data = list(self.get_view().get_table().get_data())
        self._excel_handler.set_data(current_page_data)
        self.get_view().show_state_tooltip(
            "正在导出数据...", f"正在导出数据到{file_path}"
        )
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_EXPORT_SUCCESS)
        audio.prefetch(SpeechText.SYS_EXPORT_FAIL)
        audio.speak(SpeechText.SYS_EXPORT_START)

        def run() -> None:
            self._excel_handler.export2excel(file_path)

        def finish() -> None:
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(SpeechText.SYS_EXPORT_SUCCESS)
            self.get_view().finish_state_tooltip(
                "成功", f"数据已经成功导出到{file_path}"
            )

        def failed(error: Exception) -> None:
            loguru.logger.error(f"导出表格失败:{error}")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_EXPORT_FAIL)
            self.get_view().finish_state_tooltip()
            self.get_view().show_error_dialog(
                "导出失败", f"数据没有导出到文件，请检查后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finish)
        thread.add_failure_callback(failed)
        self._run_in_thread = thread
        thread.start()

    def _export_all_filtered_data(self) -> None:
        """在后台线程按当前筛选条件查询并导出全部匹配结果到 Excel。"""
        view = self.get_view()
        if self.has_running_background_tasks():
            loguru.logger.info("已有数据库后台任务在运行，忽略本次导出全部结果请求")
            return
        current_plugin = self._get_current_plugin(view.get_plugin_select_comboBox())
        if not current_plugin:
            view.show_error_infobar(
                "插件初始化失败",
                f"插件{view.get_plugin_select_comboBox().currentText()}初始化失败",
                10,
            )
            return
        default_name = f"{current_plugin.plugin_name}_全部筛选结果.xlsx"
        file_path, _ = QFileDialog.getSaveFileName(
            view,
            "导出全部筛选结果",
            default_name,
            "Excel Files (*.xlsx)",
        )
        if not file_path:
            return

        # 在主线程采集当前筛选条件与表头类型，后台线程负责查询全部结果与写文件
        export_task = current_plugin.create_query_task(limit=None, offset=None)
        export_dataclass = current_plugin.get_table_dataclass()
        loguru.logger.debug(f"当前选择的全部筛选结果导出路径为{file_path}")
        view.show_state_tooltip(
            "正在导出全部筛选结果...", f"正在查询并导出到{file_path}"
        )
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_EXPORT_SUCCESS)
        audio.prefetch(SpeechText.SYS_EXPORT_FAIL)
        audio.speak(SpeechText.SYS_EXPORT_START)

        def run() -> int:
            outcome = export_task()
            handler = ExcelHandler()
            handler.set_dataclass(export_dataclass)
            handler.set_data(list(outcome.rows))
            handler.export2excel(file_path)
            return len(outcome.rows)

        def finish(row_count: int) -> None:
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(SpeechText.SYS_EXPORT_SUCCESS)
            view.finish_state_tooltip(
                "成功",
                f"已导出 {row_count} 条全部筛选结果到{file_path}",
            )

        def failed(error: Exception) -> None:
            loguru.logger.error(f"导出全部筛选结果失败:{error}")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_EXPORT_FAIL)
            view.finish_state_tooltip()
            view.show_error_dialog(
                "导出失败",
                f"全部筛选结果没有导出到文件，请检查后重试。\n原因：{error}",
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finish)
        thread.add_failure_callback(failed)
        self._run_in_thread = thread
        thread.start()

    def _on_cell_edit_rejected(self) -> None:
        """表格单元格尝试修改时播放报错音效，单元格本身保持原值。"""
        AudioService.instance().play_effect(SoundEffect.ERROR)

    def _on_pagination_error(self, message: str) -> None:
        """分页器输入非法页码时显示用户可见提示。

        Args:
            message: 分页器发出的错误提示文本。
        """
        self.get_view().show_warning_infobar(title="页码输入错误", content=message)

    def _connect_signal(self) -> None:
        ui = self.get_view()
        submit_btn = ui.get_submit_button()
        submit_btn.clicked.connect(self._submit)
        ui.get_plugin_select_comboBox().currentIndexChanged.connect(
            self._plugin_changed
        )
        ui.get_table().get_pagination_current_page_signal().connect(
            self._on_pagination_changed
        )
        ui.get_table().get_pagination_error_message_signal().connect(
            self._on_pagination_error
        )
        ui.get_table().get_edit_rejected_signal().connect(self._on_cell_edit_rejected)
        ui.get_refresh_action().triggered.connect(self._reflesh)
        ui.get_export_action().triggered.connect(self._export_table)
        ui.get_export_all_action().triggered.connect(self._export_all_filtered_data)
        ui.get_back_button().clicked.connect(self._on_back_clicked)
        ui.get_view_detail_button().clicked.connect(self._on_view_detail_clicked)
        ui.get_expand_range_button().clicked.connect(
            self._on_expand_range_clicked
        )
        ui.get_table().get_table().doubleClicked.connect(
            self._on_table_double_clicked
        )


if __name__ == "__main__":
    app = QApplication([])
    database_presenter = DatabasePresenter()
    database_presenter.get_view().show()
    app.exec()
