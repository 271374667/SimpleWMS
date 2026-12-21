from pathlib import Path

import loguru
from qthreadwithreturn import QThreadWithReturn

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.common.database.utils.convert import WaveConverter
from src.config import cfg
from src.core.dict_typing import CustomBaseDict, RetrievalDict
from src.model.excel_export_error import ExcelExportError
from src.model.retrieval_model import RetrievalModel
from src.table_handler import TableHandler
from src.utils.audio_service import AudioService
from src.utils.background_task_control import BackgroundTaskControl
from src.utils.export_folder_opener import ExportFolderOpener
from src.view.retrieval_view import RetrievalView


class RetrievalPresenter:
    def __init__(self):
        self._count = 0
        self._view = RetrievalView()
        self._model = RetrievalModel()
        self.run_in_thread: QThreadWithReturn | None = None
        self._table_handler = TableHandler(
            self.get_view().get_table_widget(), RetrievalDict
        )
        self.get_view().get_display_lcd().display(
            self.get_model().get_wave_lastest_number()
        )
        self._connect_signals()

        # 设置自动波次开关默认开启
        self.get_view().get_auto_wave_switch_button().setChecked(True)
        self._update_summary()

    def get_view(self) -> RetrievalView:
        return self._view

    def get_model(self) -> RetrievalModel:
        return self._model

    def has_running_background_tasks(self) -> bool:
        """判断出库导出后台任务是否仍在运行。"""
        return BackgroundTaskControl.is_running(self.run_in_thread)

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止出库后台任务。"""
        BackgroundTaskControl.stop(self.run_in_thread)

    def _table_summary(self, data: list[CustomBaseDict]) -> tuple[int, float]:
        """汇总表格中的数据件数与金额。"""
        total = 0.0
        for row in data:
            try:
                total += float(row.get("price", 0) or 0)
            except (TypeError, ValueError):
                continue
        return len(data), total

    def _update_summary(self) -> None:
        """刷新表格上方的待出库数据汇总。"""
        data = self._table_handler.get_data()
        count, total = self._table_summary(data)
        self.get_view().set_summary_text(f"当前待出库：{count} 件 · 合计 ¥{total:.2f}")

    def _current_wave_numbers(self) -> list[int]:
        """从当前表格数据汇总波次序号列表（供播报使用）。"""
        waves: list[int] = []
        for row in self._table_handler.get_data():
            serial = str(row.get("wave_serial_number", ""))
            if serial:
                waves.append(WaveConverter.convert_wave_serial_number_to_int(serial))
        return waves

    def _prefetch_confirm_speech(self) -> None:
        """表格变化后预拼接确认句与成功句，弹出确认框时可直接命中缓存。"""
        data = self._table_handler.get_data()
        if not data:
            return
        count = len(data)
        audio = AudioService.instance()
        audio.prefetch(SpeechText.outbound_confirm(count, self._current_wave_numbers()))
        audio.prefetch(SpeechText.outbound_success(count))

    def _play_scan_error(self, text: str) -> None:
        """播放逐件扫码失败音效与失败短词。"""
        audio = AudioService.instance()
        audio.play_scan_result(False)
        audio.speak(text)

    def _clear_all_table(self) -> None:
        ui = self.get_view()
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_CLEARED)
        if ui.show_mask_dialog(title="清空表格", content="确定要清空表格吗？"):
            self._table_handler.clear()
            self._update_summary()
            audio.play_effect(SoundEffect.CLEAR)
            audio.speak(SpeechText.SYS_CLEARED)

    def _delete_current_row(self) -> None:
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
            ui.get_table_widget().removeRow(current_row)
            self._update_summary()
            audio.play_effect(SoundEffect.DROP)
            audio.speak(SpeechText.SYS_ROW_DELETED)
            self._prefetch_confirm_speech()

    def _new_retrieval(self) -> None:
        self._count += 1
        ui = self.get_view()
        input_lineedit = ui.get_input_lineedit()
        input_text = input_lineedit.text()
        input_lineedit.clear()

        # 如果输入为空，那么就不做任何处理
        if not input_text:
            return

        # 如果输入的是数字，那么就根据EAN13查询
        if not input_text.isdigit():
            self._play_scan_error(SpeechText.ERR_BARCODE)
            self.get_view().show_warning_infobar(
                title="必须是数字!", content="请输入正确的EAN13,输入必须为数字"
            )
            self._append_output_textedit(input_text, "失败")
            return

        # EAN13 严格校验：必须恰好 13 位
        if len(input_text) != 13:
            self._play_scan_error(SpeechText.ERR_BARCODE)
            ui.show_warning_infobar(
                title="EAN13长度错误",
                content=f"EAN13必须为13位数字，当前输入为{len(input_text)}位：{input_text}",
            )
            self._append_output_textedit(input_text, "失败")
            return

        # 检测是否是真实的EAN13（校验位验证）
        if not self.get_model().is_real_ean13(input_text):
            self._play_scan_error(SpeechText.ERR_BARCODE)
            ui.show_warning_infobar(
                title="不是正确的EAN13",
                content=f"请输入正确的EAN13，检查您的输入:{input_text}",
            )
            self._append_output_textedit(input_text, "失败")
            return

        # 检测表格中是否已经存在该商品
        for row in range(ui.get_table_widget().rowCount()):
            if self._table_handler.is_null(row):
                break
            elif input_text == ui.get_table_widget().item(row, 5).text():
                self._play_scan_error(SpeechText.ERR_DUP)
                ui.show_warning_infobar(
                    title="商品已经存在",
                    content=f"EAN13为{input_text}的商品在表格中已经存在,不要重复添加",
                )
                self._append_output_textedit(input_text, "失败")
                return

        inventory = self.get_model().get_inventory_by_ean13(input_text)
        if inventory is None:
            self._play_scan_error(SpeechText.ERR_NOT_FOUND)
            ui.show_warning_infobar(
                title="没有找到该商品", content=f"没有找到EAN13为{input_text}的商品"
            )
            self._append_output_textedit(input_text, "失败")
            return

        # 检测商品是否已经出库
        if (
            self.get_model().is_inventory_sold(input_text)
            and not ui.get_is_repeat_switch_button().isChecked()
        ):
            self._play_scan_error(SpeechText.ERR_SOLD)
            ui.show_warning_infobar(
                title="商品已经出库", content=f"EAN13为{input_text}的商品已经出库"
            )
            self._append_output_textedit(input_text, "失败")
            return

        # 判断当前是否开启了自动波次
        if self.get_view().get_auto_wave_switch_button().isChecked():
            wave_serial_number = self.get_model().get_wave_lastest_serial_number()
        else:
            wave_int = self.get_view().get_wave_spinbox().value()
            wave_serial_number = WaveConverter.convert_int_to_wave_serial_number(
                wave_int
            )

        new_data: RetrievalDict = {
            "name": inventory.name,
            "brand": inventory.brand,
            "price": inventory.price,
            "wave_serial_number": wave_serial_number,
            "storage_time": inventory.storage_time,
            "ean13": inventory.ean13,
        }

        self._append_output_textedit(input_text, "成功")
        self._table_handler.add_row(new_data)
        self._update_summary()
        AudioService.instance().play_scan_result(True)
        self._prefetch_confirm_speech()
        loguru.logger.debug(f"添加了一行数据:{inventory}")
        return

    def _export_data(self) -> None:
        ui = self.get_view()
        data = self._table_handler.get_data()
        if not data:
            audio = AudioService.instance()
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_NO_DATA)
            ui.show_warning_infobar(
                title="无数据", content="当前没有任何数据可以导出,导出操作已终止"
            )
            return

        count = len(data)
        confirm_segments = SpeechText.outbound_confirm(
            count, self._current_wave_numbers()
        )
        success_segments = SpeechText.outbound_success(count)
        audio = AudioService.instance()
        audio.prefetch(confirm_segments)
        audio.prefetch(success_segments)
        audio.prefetch(SpeechText.ERR_RETRIEVAL_FAIL)
        audio.prefetch(SpeechText.ERR_RETRIEVAL_EXPORT_FAIL)
        audio.speak(confirm_segments)

        mask_title = "确认出库?"
        mask_content = "点击确认将会清空表格并将数据写入到数据库然后输出xlsx,出库之后无法重新入库,重新入库会当成两件衣服处理,请谨慎操作"
        if not self.get_view().show_mask_dialog(title=mask_title, content=mask_content):
            return

        def start_func() -> Path:
            return self.get_model().export_data(data)

        def finish_func(export_path: Path | None) -> None:
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(success_segments)
            ExportFolderOpener.open_if_enabled(
                export_path, bool(cfg.get(cfg.auto_open_export_folder))
            )
            location = f"：{export_path}" if export_path else "。"
            ui.show_success_infobar(
                title="出库成功",
                content=f"数据库写入成功，Excel 导出成功{location}",
                duration=-1,
            )
            ui.get_display_lcd().display(self.get_model().get_wave_lastest_number())
            ui.get_table_widget().clearContents()
            self._update_summary()
            self.get_view().finish_state_tooltip()
            loguru.logger.debug("状态提示框已经关闭")

        def failed_func(error: Exception) -> None:
            loguru.logger.error(f"出库写入失败:{error}")
            message = str(error)
            self.get_view().finish_state_tooltip()
            if isinstance(error, ExcelExportError) or "已经写入数据库" in message:
                # 数据库事务已提交，仅 Excel 生成失败：清空表格避免误重复提交
                audio.play_effect(SoundEffect.ERROR)
                audio.speak(SpeechText.ERR_RETRIEVAL_EXPORT_FAIL)
                ui.get_display_lcd().display(self.get_model().get_wave_lastest_number())
                ui.get_table_widget().clearContents()
                self._update_summary()
                self.get_view().show_error_dialog(
                    "数据库写入成功，Excel 导出失败",
                    f"数据已经写入数据库，请勿重复提交。\n原因：{message}",
                )
                return
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.ERR_RETRIEVAL_FAIL)
            self.get_view().show_error_dialog(
                "出库失败", f"数据没有写入数据库，请检查后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(start_func)
        thread.add_done_callback(finish_func)
        thread.add_failure_callback(failed_func)
        self.run_in_thread = thread
        thread.start()

        retrieval_button_pos = (
            self.get_view().get_output_table_button().frameGeometry().topLeft()
        )
        loguru.logger.debug(f"显示状态提示框在如下位置:{retrieval_button_pos}")
        self.get_view().show_state_tooltip("正在出库中...", "请稍等")

    def _on_wave_spinbox_value_changed(self, value: int) -> None:
        ui = self.get_view()
        latest_wave_number = self.get_model().get_wave_lastest_number()
        if value > latest_wave_number + 1:
            ui.show_warning_infobar(
                title="波次号错误", content="波次号不能大于最新的波次号 + 1"
            )
            ui.get_wave_spinbox().setValue(latest_wave_number + 1)
            return

    def _append_output_textedit(self, ean13: str, text: str | None = None) -> None:
        number = f"No.{self._count}"
        ean13 = f"EAN13:{ean13}"
        status = f"【{text}】" if text else "【成功】"

        pte = self.get_view().get_output_textedit()
        pte.appendPlainText(status + number + ean13)
        # 滚动到最新的位置
        pte.verticalScrollBar().setValue(pte.verticalScrollBar().maximum())

    def _connect_signals(self) -> None:
        ui = self.get_view()
        ui.get_confirm_input_button().clicked.connect(self._new_retrieval)
        ui.get_input_lineedit().returnPressed.connect(self._new_retrieval)
        ui.get_clear_table_button().clicked.connect(self._clear_all_table)
        ui.get_delete_current_row_button().clicked.connect(self._delete_current_row)
        ui.get_output_table_button().clicked.connect(self._export_data)
        ui.get_wave_spinbox().valueChanged.connect(self._on_wave_spinbox_value_changed)
        ui.get_table_widget().itemChanged.connect(lambda _item: self._update_summary())


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    storage_presenter = RetrievalPresenter()
    storage_presenter.get_view().show()
    app.exec()
