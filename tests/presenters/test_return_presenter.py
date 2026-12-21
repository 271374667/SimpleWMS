"""ReturnPresenter 测试：扫码校验、表格操作与提交退货导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from src.config import cfg
from src.core.dict_typing import ReStorageDict
from src.core.theme import Theme
from src.presenter import return_presenter as rp
from src.presenter.return_presenter import ReturnPresenter
from tests.presenters.helpers import ImmediateQThreadWithReturn, MessageRecorder


@pytest.fixture
def return_presenter(qapp, monkeypatch):
    """构造退货 Presenter 并挂载消息记录器。"""
    monkeypatch.setattr(rp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = ReturnPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _table_rows(presenter: ReturnPresenter) -> list[list[str]]:
    """读取退货表格中所有非空行文本。"""
    table = presenter.get_view().get_table_widget()
    rows: list[list[str]] = []
    for r in range(table.rowCount()):
        cells: list[str] = []
        has_value = False
        for c in range(table.columnCount()):
            item = table.item(r, c)
            if item is None:
                cells.append("")
            else:
                cells.append(item.text())
                has_value = True
        if has_value:
            rows.append(cells)
    return rows


class TestReturnPresenterInitialState:
    def test_init_state(self, return_presenter):
        presenter, _ = return_presenter
        view = presenter.get_view()
        assert view.get_table_widget().columnCount() == 8
        assert view.get_table_widget().rowCount() == 20
        assert presenter._table_handler._headers == list(
            ReStorageDict.__annotations__.keys()
        )
        headers = [
            view.get_table_widget().horizontalHeaderItem(i).text()
            for i in range(view.get_table_widget().columnCount())
        ]
        assert headers == ReturnPresenter.SHOW_HEADERS
        assert view.get_input_lineedit().isClearButtonEnabled()
        assert "0 件" in view.get_summary_label().text()
        assert view.get_summary_label().text() == "当前待退货：0 件 · 合计 ¥0.00"
        view.set_summary_text("测试汇总")
        assert view.get_summary_label().text() == "测试汇总"


class TestReturnPresenterScan:
    def test_input_validations_and_add_rows(
        self, return_presenter, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = return_presenter
        view = presenter.get_view()
        line = view.get_input_lineedit()
        # 空输入
        line.setText("")
        line.returnPressed.emit()
        assert rec.has_infobar("warning", "输入内容错误")
        # 非数字
        line.setText("abc")
        line.returnPressed.emit()
        assert rec.has_infobar("warning", "输入类型错误")
        # 非标准 EAN13（校验位错误）
        line.setText("0000000000018")
        line.returnPressed.emit()
        assert rec.has_infobar("warning", "输入格式错误")
        # 不存在商品
        missing_ean = ean13_of(9999)
        line.setText(missing_ean)
        view.get_confirm_return_button().click()
        assert rec.has_infobar("warning", "输入商品出错")

        # 未售出商品也不可退货
        wave = wave_factory("20240101001", wave_name="2024年01月01日第001波")
        unsold = inventory_factory(item_name="未售衣", batch=None, is_sold=0)
        line.setText(ean13_of(unsold.id))
        view.get_confirm_return_button().click()
        assert rec.has_infobar("warning", "输入商品出错")

        # 已售出商品成功加入
        sold = inventory_factory(
            item_name="退货衣",
            brand="牌",
            price=10.0,
            is_sold=1,
            return_times=2,
            wave=wave,
        )
        sold_ean = ean13_of(sold.id)
        line.setText(sold_ean)
        line.returnPressed.emit()
        rows = _table_rows(presenter)
        assert len(rows) == 1
        assert rows[0][0] == "退货衣"
        assert rows[0][4] == "2"
        assert rows[0][6] == "20240101001"
        assert rows[0][7] == sold_ean
        assert line.text() == ""
        assert rec.has_infobar("success", "添加成功")
        assert "1 件" in view.get_summary_label().text()
        assert "¥10.00" in view.get_summary_label().text()

        # 表格已存在重复
        line.setText(sold_ean)
        view.get_confirm_return_button().click()
        assert rec.has_infobar("warning", "商品已经存在")

        # 再添加另一件已售出商品，覆盖“已有行不匹配”的循环分支
        sold2 = inventory_factory(
            item_name="退货衣2", brand="牌", price=20.0, is_sold=1, return_times=0
        )
        line.setText(ean13_of(sold2.id))
        view.get_confirm_return_button().click()
        assert len(_table_rows(presenter)) == 2
        assert "2 件" in view.get_summary_label().text()
        assert "¥30.00" in view.get_summary_label().text()

    def test_log_output_area_records_success_and_failure(
        self, return_presenter, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = return_presenter
        view = presenter.get_view()
        log = view.get_output_textedit()
        line = view.get_input_lineedit()

        # 空输入不写日志但计数自增
        line.returnPressed.emit()
        assert presenter._count == 1
        assert log.toPlainText() == ""

        # 非数字失败
        line.setText("abc")
        line.returnPressed.emit()
        assert "【失败】No.2EAN13:abc" in log.toPlainText()

        # 格式非法失败
        line.setText("0000000000018")
        line.returnPressed.emit()
        assert "【失败】No.3EAN13:0000000000018" in log.toPlainText()

        # 未出库失败
        unsold_ean = ean13_of(inventory_factory(is_sold=0).id)
        line.setText(unsold_ean)
        line.returnPressed.emit()
        assert f"【失败】No.4EAN13:{unsold_ean}" in log.toPlainText()

        # 已出库成功并记录日志
        wave = wave_factory("20240101001")
        sold_ean = ean13_of(
            inventory_factory(item_name="退货衣", is_sold=1, wave=wave).id
        )
        line.setText(sold_ean)
        line.returnPressed.emit()
        assert f"【成功】No.5EAN13:{sold_ean}" in log.toPlainText()

        # 重复录入失败
        line.setText(sold_ean)
        line.returnPressed.emit()
        assert f"【失败】No.6EAN13:{sold_ean}" in log.toPlainText()
        text = log.toPlainText()
        assert "========" not in text
        assert len(text.splitlines()) == 5

    def test_table_row_changed_refreshes_summary(self, return_presenter, qapp):
        presenter, _ = return_presenter
        presenter._table_handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 12.5,
                "storage_time": datetime(2024, 1, 1),
                "return_times": 0,
                "batch_serial_number": "202401001",
                "wave_serial_number": "",
                "ean13": "0000000000017",
            }
        )
        presenter._update_summary()
        assert "¥12.50" in presenter.get_view().get_summary_label().text()


class TestReturnPresenterTableActions:
    def test_delete_and_clear_buttons(self, return_presenter):
        presenter, rec = return_presenter
        view = presenter.get_view()
        # 未选中行删除
        view.get_delete_current_row_button().click()
        assert rec.has_infobar("warning", "没有选中任何行！")

        presenter._table_handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1.0,
                "storage_time": datetime(2024, 1, 1),
                "return_times": 0,
                "batch_serial_number": "202401001",
                "wave_serial_number": "",
                "ean13": "0000000000017",
            }
        )
        presenter._update_summary()
        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = False
        view.get_delete_current_row_button().click()
        assert len(_table_rows(presenter)) == 1
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert _table_rows(presenter) == []
        assert view.get_summary_label().text() == "当前待退货：0 件 · 合计 ¥0.00"

        # 清空全部：取消与确认
        presenter._table_handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1.0,
                "storage_time": datetime(2024, 1, 1),
                "return_times": 0,
                "batch_serial_number": "202401001",
                "wave_serial_number": "",
                "ean13": "0000000000017",
            }
        )
        rec.dialog_result = False
        view.get_clear_table_button().click()
        assert len(_table_rows(presenter)) == 1
        rec.dialog_result = True
        view.get_clear_table_button().click()
        assert _table_rows(presenter) == []
        assert view.get_table_widget().rowCount() == 20


class TestReturnPresenterSubmit:
    def test_return_export_flow(
        self,
        return_presenter,
        inventory_factory,
        wave_factory,
        ean13_of,
        session,
        opened_paths,
    ):
        presenter, rec = return_presenter
        view = presenter.get_view()
        wave = wave_factory("20240101001")
        sold = inventory_factory(
            item_name="退货衣",
            brand="牌",
            price=10.0,
            is_sold=1,
            return_times=1,
            wave=wave,
        )
        rec.dialog_result = True
        view.get_input_lineedit().setText(ean13_of(sold.id))
        view.get_input_lineedit().returnPressed.emit()

        view.get_submit_table_button().click()
        session.refresh(sold)
        assert sold.is_sold == 0
        assert sold.return_times == 2
        assert sold.wave is None
        assert rec.has_infobar("success", "退货成功")
        success_content = rec.last_kind("success")[1]
        assert "数据库写入成功" in success_content
        assert "Excel 导出成功" in success_content
        assert _table_rows(presenter) == []
        files = list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx"))
        assert len(files) == 1
        # 退货成功后始终打开文件夹并选中导出的文件
        assert opened_paths == [str(files[0])]
        assert rec.state_tooltips and rec.finish_tooltips

    def test_return_export_empty_and_cancel(self, return_presenter):
        presenter, rec = return_presenter
        view = presenter.get_view()
        rec.dialog_result = True
        # 空表格
        view.get_submit_table_button().click()
        assert rec.has_infobar("warning", "没有数据！")
        # 有数据但取消确认
        presenter._table_handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1.0,
                "storage_time": datetime(2024, 1, 1),
                "return_times": 0,
                "batch_serial_number": "202401001",
                "wave_serial_number": "",
                "ean13": "0000000000017",
            }
        )
        rec.dialog_result = False
        view.get_submit_table_button().click()
        assert rec.dialogs
        title, content = rec.dialogs[-1]
        assert title == "确认添加?"
        assert "本次将退货 1 件" in content
        assert "合计金额 ¥1.00" in content
        assert list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx")) == []

    def test_return_export_failure_keeps_table(self, return_presenter, monkeypatch):
        presenter, rec = return_presenter
        view = presenter.get_view()
        presenter._table_handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1.0,
                "storage_time": datetime(2024, 1, 1),
                "return_times": 0,
                "batch_serial_number": "202401001",
                "wave_serial_number": "",
                "ean13": "0000000000017",
            }
        )

        def fail_export(_data):
            raise RuntimeError("数据库写入失败")

        monkeypatch.setattr(presenter.get_model(), "export_return_data", fail_export)
        rec.dialog_result = True
        view.get_submit_table_button().click()
        assert rec.error_dialogs
        assert rec.error_dialogs[-1][0] == "退货失败"
        assert len(_table_rows(presenter)) == 1
        assert not rec.has_infobar("success", "退货成功")

    def test_return_export_failure_after_db_write_clears_table(
        self, return_presenter, monkeypatch
    ):
        presenter, rec = return_presenter
        view = presenter.get_view()
        presenter._table_handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1.0,
                "storage_time": datetime(2024, 1, 1),
                "return_times": 0,
                "batch_serial_number": "202401001",
                "wave_serial_number": "",
                "ean13": "0000000000017",
            }
        )

        def fail_export(_data):
            raise RuntimeError("退货数据已经写入数据库，但生成退货 Excel 失败")

        monkeypatch.setattr(presenter.get_model(), "export_return_data", fail_export)
        rec.dialog_result = True
        view.get_submit_table_button().click()
        assert rec.error_dialogs[-1][0] == "数据库写入成功，Excel 导出失败"
        assert rec.error_dialogs[-1][1].startswith("数据已经写入数据库")
        assert "请勿重复提交" in rec.error_dialogs[-1][1]
        assert _table_rows(presenter) == []

    def test_return_validation_failure_shows_dialog_keeps_table_and_highlights(
        self,
        return_presenter,
        inventory_factory,
        wave_factory,
        ean13_of,
        session,
        monkeypatch,
    ):
        presenter, rec = return_presenter
        view = presenter.get_view()
        wave = wave_factory("20240101001")
        sold1 = inventory_factory(
            item_name="可退衣",
            brand="牌",
            price=10.0,
            is_sold=1,
            return_times=1,
            wave=wave,
        )
        sold2 = inventory_factory(
            item_name="将撤销出库衣",
            brand="牌",
            price=20.0,
            is_sold=1,
            return_times=0,
            wave=wave,
        )
        for inv in (sold1, sold2):
            view.get_input_lineedit().setText(ean13_of(inv.id))
            view.get_input_lineedit().returnPressed.emit()
        assert len(_table_rows(presenter)) == 2

        # 添加后、提交前另一件商品不再是已出库状态
        sold2.is_sold = 0
        session.commit()
        shown_failures = []
        monkeypatch.setattr(
            view,
            "show_return_failure_dialog",
            lambda failures: shown_failures.append(list(failures)),
        )
        rec.dialog_result = True
        view.get_submit_table_button().click()

        assert len(shown_failures) == 1
        failures = shown_failures[0]
        assert len(failures) == 1
        assert failures[0].ean13 == ean13_of(sold2.id)
        assert failures[0].reason == "商品未出库，无法退货"
        assert not rec.has_infobar("success", "退货成功")
        assert not rec.error_dialogs
        assert len(_table_rows(presenter)) == 2

        # 整批拒绝：两件商品都保持原状态，且不生成 Excel
        session.refresh(sold1)
        session.refresh(sold2)
        assert (
            sold1.is_sold == 1 and sold1.return_times == 1 and sold1.wave_id is not None
        )
        assert sold2.is_sold == 0 and sold2.return_times == 0
        assert list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx")) == []

        # 只有失败行高亮
        table = view.get_table_widget()
        error_color = Theme.Colors.ERROR_BACKGROUND.lower()
        assert table.item(1, 0).background().color().name() == error_color
        assert table.item(0, 0).background().color().name() != error_color

    def test_return_export_opens_folder_and_selects_file_even_when_setting_off(
        self,
        return_presenter,
        inventory_factory,
        wave_factory,
        ean13_of,
        opened_paths,
    ):
        cfg.set(cfg.auto_open_export_folder, False)
        presenter, rec = return_presenter
        view = presenter.get_view()
        wave = wave_factory("20240101001")
        sold = inventory_factory(
            item_name="自动打开退货衣",
            brand="牌",
            price=10.0,
            is_sold=1,
            wave=wave,
        )
        view.get_input_lineedit().setText(ean13_of(sold.id))
        view.get_input_lineedit().returnPressed.emit()
        rec.dialog_result = True
        view.get_submit_table_button().click()
        assert rec.has_infobar("success", "退货成功")
        files = list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx"))
        assert len(files) == 1
        assert opened_paths == [str(files[0])]
