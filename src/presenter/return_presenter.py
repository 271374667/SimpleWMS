from collections.abc import Callable
from pathlib import Path
from typing import cast

import loguru
from qthreadwithreturn import QThreadWithReturn

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.config import cfg
from src.core.dict_typing import ReStorageDict
from src.model.excel_export_error import ExcelExportError
from src.model.return_model import ReturnModel
from src.model.return_validation_error import ReturnValidationError
from src.table_handler import TableHandler
from src.utils.audio_service import AudioService
from src.utils.background_task_control import BackgroundTaskControl
from src.utils.export_folder_opener import ExportFolderOpener
from src.view.return_view import ReturnView


class ReturnPresenter:
    """退货页面交互协调：扫码校验、待退货表格维护与提交导出。"""

    SHOW_HEADERS: list[str] = [
        "名称",
        "品牌",
        "价格",
        "入库时间",
        "退货次数",
        "批次号",
        "波次号",
        "EAN13",
    ]

    def __init__(self) -> None:
        self._count: int = 0
        self._view = ReturnView()
        self._model = ReturnModel()
        self._run_in_thread: QThreadWithReturn | None = None
        self._table_handler = TableHandler(
            self.get_view().get_table_widget(), ReStorageDict
        )
        self._table_handler.set_show_headers(self.SHOW_HEADERS)
        self._connect_signals()
        self._update_summary()

    def get_view(self) -> ReturnView:
        """获取退货页面视图。"""
        return self._view

    def get_model(self) -> ReturnModel:
        """获取退货业务模型。"""
        return self._model

    def has_running_background_tasks(self) -> bool:
        """判断退货提交后台任务是否仍在运行。"""
        return BackgroundTaskControl.is_running(self._run_in_thread)

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止退货后台任务。"""
        BackgroundTaskControl.stop(self._run_in_thread)

    def _play_scan_error(self, text: str) -> None:
        """播放逐件退货扫码失败音效与失败短词。

        Args:
            text: 播报的失败短词。
        """
        audio = AudioService.instance()
        audio.play_scan_result(False)
        audio.speak(text)

    def _play_failure(self, text: str) -> None:
        """播放通用失败音效与失败短词。

        Args:
            text: 播报的失败短词。
        """
        audio = AudioService.instance()
        audio.play_effect(SoundEffect.ERROR)
        audio.speak(text)

    def _table_summary(self, data: list[ReStorageDict]) -> tuple[int, float]:
        """汇总表格中的数据件数与金额。

        Args:
            data: 表格数据行列表。

        Returns:
            件数与合计金额组成的元组。
        """
        total = 0.0
        for row in data:
            try:
                total += float(row.get("price", 0) or 0)
            except (TypeError, ValueError):
                continue
        return len(data), total

    def _update_summary(self) -> None:
        """刷新表格上方的待退货数据汇总。"""
        data = self._table_handler.get_data()
        count, total = self._table_summary(data)
        self.get_view().set_summary_text(f"当前待退货：{count} 件 · 合计 ¥{total:.2f}")

    def _with_table_signals_blocked(self, operation: Callable[[], None]) -> None:
        """阻塞表格信号执行批量操作后再刷新汇总。

        Args:
            operation: 需要执行的表格操作。
        """
        table = self.get_view().get_table_widget()
        table.blockSignals(True)
        try:
            operation()
        finally:
            table.blockSignals(False)
        self._update_summary()

    def _clear_table(self) -> None:
        """清空待退货表格并刷新汇总。"""
        self.get_view().clear_failure_highlight()
        self._with_table_signals_blocked(self._table_handler.clear)

    def _add_row(self, row: ReStorageDict) -> None:
        """追加一行退货数据并刷新汇总。

        Args:
            row: 退货数据行。
        """
        self.get_view().clear_failure_highlight()
        self._with_table_signals_blocked(lambda: self._table_handler.add_row(row))

    def _append_output_textedit(self, ean13: str, text: str | None = None) -> None:
        """向日志输出区追加一条扫码结果并滚动到最新位置。

        Args:
            ean13: 本次输入的 EAN13 文本。
            text: 结果状态文本，为空时按成功处理。
        """
        number = f"No.{self._count}"
        ean13_text = f"EAN13:{ean13}"
        status = f"【{text}】" if text else "【成功】"
        pte = self.get_view().get_output_textedit()
        pte.appendPlainText(status + number + ean13_text)
        pte.verticalScrollBar().setValue(pte.verticalScrollBar().maximum())

    def _on_add_button_clicked(self) -> None:
        """确认退货按钮点击或输入框回车事件：校验并添加一行退货数据。"""
        self._count += 1
        ui = self.get_view()
        input_lineedit = ui.get_input_lineedit()
        current_text = input_lineedit.text()
        input_lineedit.clear()
        if not current_text:
            self._play_scan_error(SpeechText.ERR_BARCODE)
            ui.show_warning_infobar(
                title="输入内容错误", content="您当前没有输入任何内容,请检查您的输入"
            )
            return

        if not current_text.isdigit():
            self._play_scan_error(SpeechText.ERR_BARCODE)
            ui.show_warning_infobar(title="输入类型错误", content="输入必须为数字")
            self._append_output_textedit(current_text, "失败")
            return

        if not self.get_model().is_real_ean13(current_text):
            self._play_scan_error(SpeechText.ERR_BARCODE)
            ui.show_warning_infobar(
                title="输入格式错误", content="您输入的不是标准的EAN13,请检查您的输入"
            )
            self._append_output_textedit(current_text, "失败")
            return

        if not self.get_model().is_inventory_sold(current_text):
            self._play_scan_error(SpeechText.ERR_NOT_RETURNABLE)
            ui.show_warning_infobar(
                title="输入商品出错",
                content="您输入的商品未出库或者不存在,请检查您的输入",
            )
            self._append_output_textedit(current_text, "失败")
            return

        for row in range(ui.get_table_widget().rowCount()):
            if self._table_handler.is_null(row):
                break
            ean_item = ui.get_table_widget().item(row, 7)
            if ean_item is not None and current_text == ean_item.text():
                self._play_scan_error(SpeechText.ERR_DUP)
                ui.show_warning_infobar(
                    title="商品已经存在",
                    content=f"EAN13为{current_text}的商品在表格中已经存在,不要重复添加",
                )
                self._append_output_textedit(current_text, "失败")
                return

        row_data = self.get_model().get_inventory_by_ean13(current_text)
        self._add_row(row_data)
        self._append_output_textedit(current_text, "成功")
        AudioService.instance().play_scan_result(True)
        loguru.logger.debug(f"添加了一行退货数据:{row_data}")
        ui.get_input_lineedit().setFocus()
        ui.show_success_infobar(title="添加成功", content="已经成功添加了一行数据")

    def _clear_all_table(self) -> None:
        """清空全部按钮点击事件。"""
        ui = self.get_view()
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_CLEARED)
        if ui.show_mask_dialog(title="清空表格", content="确定要清空表格吗？"):
            self._clear_table()
            audio.play_effect(SoundEffect.CLEAR)
            audio.speak(SpeechText.SYS_CLEARED)
            loguru.logger.debug("清空了退货表格")

    def _delete_current_row(self) -> None:
        """删除当前行按钮点击事件。"""
        ui = self.get_view()
        current_row = ui.get_table_widget().currentRow()
        if current_row == -1:
            ui.show_warning_infobar(
                title="没有选中任何行！", content="请选中要删除的行"
            )
            return

        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_ROW_DELETED)
        if ui.show_mask_dialog(title="删除当前行", content="确定要删除当前行吗？"):
            table = ui.get_table_widget()
            table.blockSignals(True)
            try:
                table.removeRow(current_row)
            finally:
                table.blockSignals(False)
            self.get_view().clear_failure_highlight()
            self._update_summary()
            audio.play_effect(SoundEffect.DROP)
            audio.speak(SpeechText.SYS_ROW_DELETED)
            loguru.logger.debug(f"删除了一行退货数据:{current_row}")

    def _submit_return_data(self) -> None:
        """提交退货数据：确认后在后台线程写入数据库并导出 Excel。"""
        data = cast(list[ReStorageDict], self._table_handler.get_data())
        if not data:
            self._play_failure(SpeechText.SYS_NO_DATA)
            self.get_view().show_warning_infobar(
                title="没有数据！", content="请先添加数据"
            )
            return

        count, total = self._table_summary(data)
        confirm_segments = SpeechText.return_confirm(count)
        success_segments = SpeechText.return_success(count)
        audio = AudioService.instance()
        audio.prefetch(confirm_segments)
        audio.prefetch(success_segments)
        audio.prefetch(SpeechText.ERR_RETURN_FAIL)
        audio.prefetch(SpeechText.ERR_RETURN_EXPORT_FAIL)
        audio.speak(confirm_segments)

        mask_title = "确认添加?"
        mask_content = (
            f"本次将退货 {count} 件，合计金额 ¥{total:.2f}\n"
            "点击确认将会清空表格并将退货数据修改同步至数据库"
        )
        if not self.get_view().show_mask_dialog(title=mask_title, content=mask_content):
            return

        def run_func() -> Path:
            return self.get_model().export_return_data(data)

        def finish_func(export_path: Path | None) -> None:
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(success_segments)
            self.get_view().finish_state_tooltip()
            loguru.logger.debug("状态提示框已经关闭")
            ExportFolderOpener.open_if_enabled(
                export_path, bool(cfg.get(cfg.auto_open_export_folder))
            )
            location = f"：{export_path}" if export_path else "。"
            self.get_view().show_success_infobar(
                title="退货成功",
                content=f"数据库写入成功，Excel 导出成功{location}",
                duration=-1,
            )
            self._clear_table()
            loguru.logger.info(f"修改了{len(data)}条退货数据到数据库中")

        def failed_func(error: Exception) -> None:
            loguru.logger.error(f"退货数据写入失败:{error}")
            message = str(error)
            self.get_view().finish_state_tooltip()
            if isinstance(error, ReturnValidationError):
                audio.play_effect(SoundEffect.ERROR)
                audio.speak(SpeechText.ERR_RETURN_FAIL)
                failures = error.failures
                self.get_view().highlight_failed_rows(
                    [failure.ean13 for failure in failures]
                )
                self.get_view().show_return_failure_dialog(failures)
                return
            if isinstance(error, ExcelExportError) or "已经写入数据库" in message:
                audio.play_effect(SoundEffect.ERROR)
                audio.speak(SpeechText.ERR_RETURN_EXPORT_FAIL)
                self._clear_table()
                self.get_view().show_error_dialog(
                    "数据库写入成功，Excel 导出失败",
                    f"数据已经写入数据库，请勿重复提交。\n原因：{message}",
                )
                return
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.ERR_RETURN_FAIL)
            self.get_view().show_error_dialog(
                "退货失败", f"退货数据没有写入数据库，请检查后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run_func)
        thread.add_done_callback(finish_func)
        thread.add_failure_callback(failed_func)
        self._run_in_thread = thread
        thread.start()
        save_btn_pos = (
            self.get_view().get_submit_table_button().frameGeometry().topLeft()
        )
        loguru.logger.debug(f"显示状态提示框在如下位置:{save_btn_pos}")
        self.get_view().show_state_tooltip("正在导出数据", "请稍等...")

    def _connect_signals(self) -> None:
        """绑定视图控件信号到对应交互方法。"""
        ui = self.get_view()
        ui.get_confirm_return_button().clicked.connect(self._on_add_button_clicked)
        ui.get_input_lineedit().returnPressed.connect(self._on_add_button_clicked)
        ui.get_delete_current_row_button().clicked.connect(self._delete_current_row)
        ui.get_clear_table_button().clicked.connect(self._clear_all_table)
        ui.get_submit_table_button().clicked.connect(self._submit_return_data)
        ui.get_table_widget().itemChanged.connect(lambda _item: self._update_summary())


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    return_presenter = ReturnPresenter()
    return_presenter.get_view().show()
    app.exec()
