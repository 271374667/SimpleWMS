import re
from collections.abc import Callable
from pathlib import Path

import loguru
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCompleter, QLineEdit
from qthreadwithreturn import QThreadWithReturn

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.common.database.utils.convert import BatchConverter
from src.common.database.utils.serial_number import BatchSerialNumberLimitError
from src.config import cfg
from src.core.dict_typing import CustomBaseDict, StorageDict
from src.model.excel_export_error import ExcelExportError
from src.model.storage_model import StorageModel
from src.table_handler import TableHandler
from src.utils.audio_service import AudioService
from src.utils.background_task_control import BackgroundTaskControl
from src.utils.export_folder_opener import ExportFolderOpener
from src.view.storage_view import StorageView


class StoragePresenter:
    def __init__(self):
        self._view = StorageView()
        self._model = StorageModel()
        self._run_in_thread: QThreadWithReturn | None = None
        self._product_history: list[tuple[str, str, float]] = []
        self._name_completer: QCompleter | None = None
        self._brand_completer: QCompleter | None = None
        self._table_handler = TableHandler(
            self.get_view().get_table_widget(), StorageDict
        )
        try:
            latest_batch_number = self.get_model().get_newest_batch_number()
        except BatchSerialNumberLimitError:
            latest_batch_number = 999
        self.get_view().get_display_lcd().display(latest_batch_number)
        if latest_batch_number < 999:
            self.get_view().get_batch_spinbox().setValue(latest_batch_number + 1)
        self._connect_signals()

        # 设置自动批次开关默认开启
        self.get_view().get_auto_switch_button().setChecked(True)
        self._load_product_history()
        self._update_summary()

    def get_view(self) -> StorageView:
        return self._view

    def get_model(self) -> StorageModel:
        return self._model

    def has_running_background_tasks(self) -> bool:
        """判断入库导出后台任务是否仍在运行。"""
        return BackgroundTaskControl.is_running(self._run_in_thread)

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止入库后台任务。"""
        BackgroundTaskControl.stop(self._run_in_thread)

    def _play_failure(self, text: str) -> None:
        """播放通用失败音效与失败短词。"""
        audio = AudioService.instance()
        audio.play_effect(SoundEffect.ERROR)
        audio.speak(text)

    @staticmethod
    def _normalize_text(text: str) -> str:
        """去除首尾空白并把连续空白（含全角空格）合并为单个空格。"""
        return re.sub(r"\s+", " ", text.replace("\u3000", " ")).strip()

    def _load_product_history(self) -> None:
        """加载历史商品并绑定名称/品牌输入联想。"""
        try:
            history = self.get_model().get_recent_product_suggestions()
        except Exception as error:
            loguru.logger.warning(f"加载历史商品联想失败:{error}")
            return
        self._product_history = history

        names: list[str] = []
        brands: list[str] = []
        seen_names: set[str] = set()
        seen_brands: set[str] = set()
        for name, brand, _price in history:
            if name not in seen_names:
                names.append(name)
                seen_names.add(name)
            if brand not in seen_brands:
                brands.append(brand)
                seen_brands.add(brand)

        ui = self.get_view()
        self._name_completer = self._attach_completer(
            names, ui.get_clothes_name_lineedit(), self._on_name_activated
        )
        self._brand_completer = self._attach_completer(
            brands, ui.get_brand_lineedit(), self._on_brand_activated
        )

    def _attach_completer(
        self,
        values: list[str],
        line_edit: QLineEdit,
        callback: Callable[[str], None],
    ) -> QCompleter:
        """为输入框创建包含匹配的历史联想补全器。"""
        completer = QCompleter(values, line_edit)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setMaxVisibleItems(10)
        completer.activated[str].connect(callback)
        line_edit.setCompleter(completer)
        return completer

    def _canonicalize_brand(self, brand: str) -> str:
        """按历史品牌统一大小写写法，避免 Nike / NIKE 被拆成两个品牌。"""
        normalized = self._normalize_text(brand)
        if not normalized:
            return normalized
        for _name, known_brand, _price in self._product_history:
            if known_brand.casefold() == normalized.casefold():
                return known_brand
        return normalized

    def _on_name_activated(self, text: str) -> None:
        """从名称联想选择历史商品时自动填充品牌与价格。"""
        name = self._normalize_text(text)
        entries = [row for row in self._product_history if row[0] == name]
        if not entries:
            return
        matched_name, brand, price = entries[0]
        ui = self.get_view()
        ui.get_clothes_name_lineedit().setText(matched_name)
        ui.get_brand_lineedit().setText(brand)
        ui.get_price_doublespinbox().setValue(float(price))

    def _on_brand_activated(self, text: str) -> None:
        """从品牌联想选择历史品牌时统一写法并按名称带出价格。"""
        brand = self._canonicalize_brand(text)
        ui = self.get_view()
        ui.get_brand_lineedit().setText(brand)
        name = self._normalize_text(ui.get_clothes_name_lineedit().text())
        if not name:
            return
        matched = [
            row
            for row in self._product_history
            if row[0] == name and row[1].casefold() == brand.casefold()
        ]
        if matched and len({row[2] for row in matched}) == 1:
            ui.get_price_doublespinbox().setValue(float(matched[0][2]))

    def _on_name_editing_finished(self) -> None:
        """名称输入结束时规范化空白，并在条件唯一时自动补全品牌和价格。"""
        ui = self.get_view()
        raw_name = ui.get_clothes_name_lineedit().text()
        name = self._normalize_text(raw_name)
        if name != raw_name:
            ui.get_clothes_name_lineedit().setText(name)
        if not name:
            return
        entries = [row for row in self._product_history if row[0] == name]
        if not entries:
            return

        raw_brand = ui.get_brand_lineedit().text()
        brand_text = self._normalize_text(raw_brand)
        if not brand_text:
            brands = {row[1] for row in entries}
            if len(brands) == 1:
                brand = next(iter(brands))
                prices = {row[2] for row in entries if row[1] == brand}
                ui.get_brand_lineedit().setText(brand)
                if len(prices) == 1 and ui.get_price_doublespinbox().value() == 0:
                    ui.get_price_doublespinbox().setValue(float(next(iter(prices))))
            return

        brand = self._canonicalize_brand(brand_text)
        if brand != raw_brand:
            ui.get_brand_lineedit().setText(brand)
        matched = [row for row in entries if row[1].casefold() == brand.casefold()]
        if (
            matched
            and len({row[2] for row in matched}) == 1
            and ui.get_price_doublespinbox().value() == 0
        ):
            ui.get_price_doublespinbox().setValue(float(matched[0][2]))

    def _on_brand_editing_finished(self) -> None:
        """品牌输入结束时规范化写法，并在名称已匹配时补全价格。"""
        ui = self.get_view()
        raw_brand = ui.get_brand_lineedit().text()
        brand = self._canonicalize_brand(raw_brand)
        if brand != raw_brand:
            ui.get_brand_lineedit().setText(brand)
        if not brand:
            return
        name = self._normalize_text(ui.get_clothes_name_lineedit().text())
        if not name:
            return
        matched = [
            row
            for row in self._product_history
            if row[0] == name and row[1].casefold() == brand.casefold()
        ]
        if (
            matched
            and len({row[2] for row in matched}) == 1
            and ui.get_price_doublespinbox().value() == 0
        ):
            ui.get_price_doublespinbox().setValue(float(matched[0][2]))

    def _focus_name_for_next_entry(self) -> None:
        """提交到表格后把焦点移回名称输入框并全选，便于连续录入。"""
        name_edit = self.get_view().get_clothes_name_lineedit()
        name_edit.setFocus()
        name_edit.selectAll()

    def _table_summary(
        self, data: list[CustomBaseDict]
    ) -> tuple[int, float, list[str]]:
        """汇总表格中的数据件数、金额与批次列表。"""
        total = 0.0
        batches: set[str] = set()
        for row in data:
            try:
                total += float(row.get("price", 0) or 0)
            except (TypeError, ValueError):
                continue
            serial = str(row.get("batch_serial_number", ""))
            if serial:
                batches.add(serial)
        return len(data), total, sorted(batches)

    def _update_summary(self) -> None:
        """刷新表格上方的待处理数据汇总。"""
        ui = self.get_view()
        data = self._table_handler.get_data()
        count, total, batches = self._table_summary(data)
        if not data:
            ui.set_summary_text("当前待入库：0 件 · 合计 ¥0.00")
            return
        batch_text = "、".join(batches) if batches else "未指定"
        ui.set_summary_text(
            f"当前待入库：{count} 件 · 合计 ¥{total:.2f} · 批次：{batch_text}"
        )

    def _with_table_signals_blocked(self, operation: Callable[[], None]) -> None:
        """阻塞表格信号执行批量操作后再刷新汇总，避免逐单元格重复计算。"""
        table = self.get_view().get_table_widget()
        table.blockSignals(True)
        try:
            operation()
        finally:
            table.blockSignals(False)
        self._update_summary()

    def _clear_table(self) -> None:
        """清空待处理表格并刷新汇总。"""
        self._with_table_signals_blocked(self._table_handler.clear)

    def _add_rows(self, rows: list[StorageDict]) -> None:
        """追加多行入库数据并刷新汇总。"""
        self._with_table_signals_blocked(lambda: self._table_handler.add_rows(rows))

    def _current_batch_numbers(self) -> list[int]:
        """从当前表格数据汇总批次序号列表（供播报使用）。"""
        batches: list[int] = []
        for row in self._table_handler.get_data():
            serial = str(row.get("batch_serial_number", ""))
            if serial:
                batches.append(
                    BatchConverter.convert_batch_serial_number_to_int(serial)
                )
        return batches

    def _prefetch_confirm_speech(self) -> None:
        """表格变化后预拼接普通入库的确认句与成功句。"""
        data = self._table_handler.get_data()
        if not data:
            return
        count = len(data)
        audio = AudioService.instance()
        audio.prefetch(SpeechText.storage_confirm(count, self._current_batch_numbers()))
        audio.prefetch(SpeechText.storage_success(count))

    def _on_confirm_button_clicked(self) -> None:
        """确认按钮点击事件,将数据添加到表格中"""
        ui = self.get_view()
        # 回车提交时也先按历史记录补全可唯一确定的品牌与价格
        self._on_name_editing_finished()
        item_name = self._normalize_text(ui.get_clothes_name_lineedit().text())
        brand = self._canonicalize_brand(ui.get_brand_lineedit().text())
        if item_name != ui.get_clothes_name_lineedit().text():
            ui.get_clothes_name_lineedit().setText(item_name)
        if brand != ui.get_brand_lineedit().text():
            ui.get_brand_lineedit().setText(brand)
        price = ui.get_price_doublespinbox().value()
        batch = ui.get_batch_spinbox().value()
        quantity = ui.get_print_number_spinbox().value()
        auto_switch = ui.get_auto_switch_button().isChecked()

        if not item_name:
            self._play_failure(SpeechText.ERR_NEED_NAME)
            ui.get_clothes_name_lineedit().setFocus()
            ui.show_warning_infobar(
                title="衣服名称为空！", content="请重新输入衣服名称"
            )
            loguru.logger.debug("衣服名称为空！")
            return

        if not brand:
            self._play_failure(SpeechText.ERR_NEED_BRAND)
            ui.get_brand_lineedit().setFocus()
            ui.show_warning_infobar(title="品牌为空！", content="请重新输入品牌")
            loguru.logger.debug("品牌为空！")
            return

        if not price or price == 0:
            self._play_failure(SpeechText.ERR_NEED_PRICE)
            ui.get_price_doublespinbox().setFocus()
            ui.show_warning_infobar(
                title="价格不能为零或者空！", content="请重新输入价格"
            )
            loguru.logger.debug("价格不能为零或者空！")
            return

        if not auto_switch:
            try:
                latest_batch = self.get_model().get_newest_batch_number()
            except BatchSerialNumberLimitError as error:
                self._show_batch_limit_error(error)
                return
            if batch > latest_batch + 1:
                self._play_failure(SpeechText.ERR_BATCH_TOO_BIG)
                ui.show_warning_infobar(
                    "批次过大!", "您的批次号不能超过当前最新的批次号+1"
                )
                loguru.logger.debug("批次过大!")
                return

            # 将数据添加到表格中
            new_data_list: list[StorageDict] = []
            for _ in range(quantity):
                new_data: StorageDict = {
                    "name": item_name,
                    "brand": brand,
                    "price": price,
                    "batch_serial_number": self.get_model().gen_batch_serial_number(
                        batch
                    ),
                }
                new_data_list.append(new_data)
            self._add_rows(new_data_list)
            audio = AudioService.instance()
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(SpeechText.storage_added(quantity, [batch]))
            self._prefetch_confirm_speech()
            self._focus_name_for_next_entry()
            return

        # 如果是自动切换，那么就需要先获取最新的批次
        try:
            batch_serial_number = self.get_model().get_newest_batch_serial_number()
        except BatchSerialNumberLimitError as error:
            self._show_batch_limit_error(error)
            return
        new_data_list: list[StorageDict] = []
        for _ in range(quantity):
            new_data: StorageDict = {
                "name": item_name,
                "brand": brand,
                "price": price,
                "batch_serial_number": batch_serial_number,
            }
            new_data_list.append(new_data)
        self._add_rows(new_data_list)
        batch_sequence = BatchConverter.convert_batch_serial_number_to_int(
            batch_serial_number
        )
        audio = AudioService.instance()
        audio.play_effect(SoundEffect.SUCCESS)
        audio.speak(SpeechText.storage_added(quantity, [batch_sequence]))
        self._prefetch_confirm_speech()
        self._focus_name_for_next_entry()
        loguru.logger.debug(
            f"添加了一行数据:{item_name} {brand} {price} {batch_serial_number} {quantity}"
        )

    def _clear_all_table(self) -> None:
        ui = self.get_view()
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_CLEARED)

        if ui.show_mask_dialog(title="清空表格", content="确定要清空表格吗？"):
            self._clear_table()
            audio.play_effect(SoundEffect.CLEAR)
            audio.speak(SpeechText.SYS_CLEARED)
            loguru.logger.debug("清空了表格")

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
            table = ui.get_table_widget()
            table.blockSignals(True)
            try:
                table.removeRow(current_row)
            finally:
                table.blockSignals(False)
            self._update_summary()
            audio.play_effect(SoundEffect.DROP)
            audio.speak(SpeechText.SYS_ROW_DELETED)
            loguru.logger.debug(f"删除了一行数据:{current_row}")

    def _export_normal_data_to_excel(self) -> None:
        """导出数据到Excel"""
        data: list[StorageDict] = self._table_handler.get_data()
        if not data:
            audio = AudioService.instance()
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_NO_DATA)
            self.get_view().show_warning_infobar(
                title="没有数据！", content="请先添加数据"
            )
            return

        count, total, batches = self._table_summary(data)
        confirm_segments = SpeechText.storage_confirm(
            count, self._current_batch_numbers()
        )
        success_segments = SpeechText.storage_success(count)
        audio = AudioService.instance()
        audio.prefetch(confirm_segments)
        audio.prefetch(success_segments)
        audio.prefetch(SpeechText.ERR_STORAGE_FAIL)
        audio.prefetch(SpeechText.ERR_STORAGE_EXPORT_FAIL)
        audio.speak(confirm_segments)

        summary_text = f"本次将入库 {count} 件，合计金额 ¥{total:.2f}"
        if batches:
            summary_text += f"，批次：{'、'.join(batches)}"
        mask_title = "确认添加?"
        mask_content = (
            f"{summary_text}\n"
            "点击确认将会清空表格并将数据添加到数据库,在还没添加之前您可以在表格里面对数据双击进行修改"
        )
        if not self.get_view().show_mask_dialog(title=mask_title, content=mask_content):
            return

        def run_func() -> Path:
            return self.get_model().export_data(data)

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
                title="入库成功",
                content=f"数据库写入成功，Excel 导出成功{location}",
                duration=-1,
            )
            self._clear_table()
            self._load_product_history()
            loguru.logger.info("导出了数据到Excel和数据库")

        def failed_func(error: Exception) -> None:
            loguru.logger.error(f"普通入库写入失败:{error}")
            message = str(error)
            self.get_view().finish_state_tooltip()
            if isinstance(error, ExcelExportError) or "已经写入数据库" in message:
                # 数据库事务已提交，仅 Excel 生成失败：清空表格避免误重复提交
                audio.play_effect(SoundEffect.ERROR)
                audio.speak(SpeechText.ERR_STORAGE_EXPORT_FAIL)
                self._clear_table()
                self._load_product_history()
                self.get_view().show_error_dialog(
                    "数据库写入成功，Excel 导出失败",
                    f"数据已经写入数据库，请勿重复提交。\n原因：{message}",
                )
                return
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.ERR_STORAGE_FAIL)
            self.get_view().show_error_dialog(
                "入库失败", f"数据没有写入数据库，请检查后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run_func)
        thread.add_done_callback(finish_func)
        thread.add_failure_callback(failed_func)
        self._run_in_thread = thread
        thread.start()
        save_btn_pos = self.get_view().get_save_table_button().frameGeometry().topLeft()
        loguru.logger.debug(f"显示状态提示框在如下位置:{save_btn_pos}")
        self.get_view().show_state_tooltip("正在导出数据", "请稍等...")

    def _on_batch_spinbox_value_changed(self, value: int) -> None:
        """批次号输入框值改变事件"""
        ui = self.get_view()
        try:
            latest_batch = self.get_model().get_newest_batch_number()
        except BatchSerialNumberLimitError as error:
            self._show_batch_limit_error(error)
            return
        if value > latest_batch + 1:
            self._play_failure(SpeechText.ERR_BATCH_TOO_BIG)
            ui.show_warning_infobar("批次过大!", "您的批次号不能超过当前最新的批次号+1")
            ui.get_batch_spinbox().setValue(latest_batch + 1)
            return

    def _show_batch_limit_error(self, error: BatchSerialNumberLimitError) -> None:
        """显示批次序号达到上限的错误提示。"""
        self._play_failure(SpeechText.ERR_BATCH_LIMIT)
        self.get_view().show_error_infobar(title="批次号已达上限", content=str(error))

    def _connect_signals(self) -> None:
        ui = self.get_view()
        ui.get_confirm_button().clicked.connect(self._on_confirm_button_clicked)
        ui.get_clear_table_button().clicked.connect(self._clear_all_table)
        ui.get_delete_current_row_button().clicked.connect(self._delete_current_row)
        ui.get_save_table_button().clicked.connect(self._export_normal_data_to_excel)
        ui.get_batch_spinbox().valueChanged.connect(
            self._on_batch_spinbox_value_changed
        )
        ui.get_clothes_name_lineedit().returnPressed.connect(
            self._on_confirm_button_clicked
        )
        ui.get_brand_lineedit().returnPressed.connect(self._on_confirm_button_clicked)
        ui.get_clothes_name_lineedit().editingFinished.connect(
            self._on_name_editing_finished
        )
        ui.get_brand_lineedit().editingFinished.connect(self._on_brand_editing_finished)
        ui.get_table_widget().itemChanged.connect(lambda _item: self._update_summary())


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])

    storage_presenter = StoragePresenter()
    storage_presenter.get_view().show()
    app.exec()
