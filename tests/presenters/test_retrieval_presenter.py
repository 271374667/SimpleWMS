"""RetrievalPresenter 测试：扫码校验、重复出库、表格操作与确认出库。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from src.config import cfg
from src.model.excel_export_error import ExcelExportError
from src.presenter import retrieval_presenter as rp
from src.presenter.retrieval_presenter import RetrievalPresenter
from tests.presenters.helpers import ImmediateQThreadWithReturn, MessageRecorder


@pytest.fixture
def retrieval_presenter(qapp, monkeypatch):
    monkeypatch.setattr(rp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = RetrievalPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _table_rows(presenter):
    table = presenter.get_view().get_table_widget()
    return [
        [table.item(r, c).text() if table.item(r, c) else "" for c in range(6)]
        for r in range(table.rowCount())
        if any(table.item(r, c) for c in range(6))
    ]


def _scan(presenter, ean: str, use_enter: bool = False):
    view = presenter.get_view()
    view.get_input_lineedit().setText(ean)
    if use_enter:
        view.get_input_lineedit().returnPressed.emit()
    else:
        view.get_confirm_input_button().click()


class TestRetrievalPresenterScan:
    def test_init_state(self, retrieval_presenter, session):
        presenter, _ = retrieval_presenter
        view = presenter.get_view()
        assert view.get_auto_wave_switch_button().isChecked() is True
        assert view.get_wave_spinbox().isHidden() is False
        assert view.get_wave_spinbox().isEnabled() is False
        assert view.get_wave_spinbox().toolTip() == view.AUTO_WAVE_DISABLED_TOOLTIP
        assert view.get_summary_label().text() == "当前待出库：0 件 · 合计 ¥0.00"
        assert (
            view.get_display_lcd().value()
            == presenter.get_model().get_wave_lastest_number()
        )
        from src.common.database.entity import model

        # 初始化只预览波次号，不写入数据库
        assert session.query(model.Wave).count() == 0

    def test_scan_validation_failures_and_logs(self, retrieval_presenter, ean13_of):
        presenter, rec = retrieval_presenter
        view = presenter.get_view()
        log = view.get_output_textedit()

        # 空输入：计数自增但无日志
        _scan(presenter, "")
        assert presenter._count == 1
        assert log.toPlainText() == ""

        _scan(presenter, "abc")
        assert presenter._count == 2
        assert rec.has_infobar("warning", "必须是数字!")
        text = log.toPlainText()
        assert "【失败】No.2EAN13:abc" in text
        assert "========" not in text

        _scan(presenter, "123")
        assert rec.has_infobar("warning", "EAN13长度错误")
        assert "【失败】No.3EAN13:123" in log.toPlainText()

        _scan(presenter, "0000000000018")
        assert rec.has_infobar("warning", "不是正确的EAN13")
        assert "【失败】No.4EAN13:0000000000018" in log.toPlainText()

        _scan(presenter, ean13_of(9999))
        assert rec.has_infobar("warning", "没有找到该商品")
        assert "【失败】No.5EAN13:" in log.toPlainText()

    def test_success_auto_and_manual_wave(
        self, retrieval_presenter, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = retrieval_presenter
        view = presenter.get_view()
        batch_inv = inventory_factory(
            item_name="衣",
            brand="牌",
            price=12.5,
            is_sold=0,
        )
        batch_inv.batch.created_time = datetime(2024, 1, 1, 12, 0, 0)
        from src.common.database import Session

        Session.commit()
        ean = ean13_of(batch_inv.id)
        _scan(presenter, ean, use_enter=True)
        rows = _table_rows(presenter)
        assert len(rows) == 1
        assert rows[0][0] == "衣"
        assert rows[0][1] == "牌"
        assert rows[0][2] == "12.5"
        now = datetime.now()
        assert rows[0][3] == f"{now.year}{now.month:02d}{now.day:02d}001"
        assert rows[0][4] == "2024-01-01 12:00:00"
        assert rows[0][5] == ean
        assert "【成功】No.1EAN13:" in view.get_output_textedit().toPlainText()
        assert view.get_summary_label().text() == "当前待出库：1 件 · 合计 ¥12.50"

        # 重复录入（表格中已存在）
        _scan(presenter, ean)
        assert rec.has_infobar("warning", "商品已经存在")

        # 关闭自动波次后使用手动波次
        view.get_auto_wave_switch_button().setChecked(False)
        assert view.get_wave_spinbox().isHidden() is False
        assert view.get_wave_spinbox().isEnabled() is True
        assert "出货波次" in view.get_wave_spinbox().toolTip()
        view.get_wave_spinbox().setValue(2)
        inv2 = inventory_factory(item_name="裤", brand="牌", price=20.0, is_sold=0)
        _scan(presenter, ean13_of(inv2.id))
        rows = _table_rows(presenter)
        assert len(rows) == 2
        assert rows[1][3] == f"{now.year}{now.month:02d}{now.day:02d}002"
        assert view.get_summary_label().text() == "当前待出库：2 件 · 合计 ¥32.50"

    def test_sold_duplicate_allowed_only_with_switch(
        self, retrieval_presenter, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = retrieval_presenter
        view = presenter.get_view()
        wave = wave_factory("20240101001")
        inv = inventory_factory(item_name="已售衣", is_sold=1, wave=wave)
        ean = ean13_of(inv.id)

        _scan(presenter, ean)
        assert rec.has_infobar("warning", "商品已经出库")
        assert _table_rows(presenter) == []

        view.get_is_repeat_switch_button().setChecked(True)
        _scan(presenter, ean)
        rows = _table_rows(presenter)
        assert len(rows) == 1
        assert rows[0][5] == ean
        assert "【成功】No.2EAN13:" in view.get_output_textedit().toPlainText()

    def test_append_output_textedit_default_status(self, retrieval_presenter):
        presenter, _ = retrieval_presenter
        presenter._append_output_textedit("0000000000017")
        text = presenter.get_view().get_output_textedit().toPlainText()
        assert "【成功】No.0EAN13:0000000000017" in text

    def test_wave_spinbox_changed_clamps(self, retrieval_presenter):
        presenter, rec = retrieval_presenter
        view = presenter.get_view()
        latest = presenter.get_model().get_wave_lastest_number()
        # 合法值不提示
        view.get_wave_spinbox().setValue(latest + 1)
        assert rec.has_infobar("warning", "波次号错误") is False
        # 非法值提示并回退
        view.get_wave_spinbox().setValue(latest + 5)
        assert rec.has_infobar("warning", "波次号错误")
        assert view.get_wave_spinbox().value() == latest + 1


class TestRetrievalPresenterTableAndExport:
    def test_delete_and_clear_buttons(
        self, retrieval_presenter, inventory_factory, ean13_of
    ):
        presenter, rec = retrieval_presenter
        view = presenter.get_view()
        view.get_delete_current_row_button().click()
        assert rec.has_infobar("warning", "没有选中任何行！")

        for i in range(2):
            inv = inventory_factory(item_name=f"衣{i}", is_sold=0)
            _scan(presenter, ean13_of(inv.id))
        assert len(_table_rows(presenter)) == 2

        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = False
        view.get_delete_current_row_button().click()
        assert len(_table_rows(presenter)) == 2
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert len(_table_rows(presenter)) == 1
        assert "1 件" in view.get_summary_label().text()

        rec.dialog_result = False
        view.get_clear_table_button().click()
        assert len(_table_rows(presenter)) == 1
        rec.dialog_result = True
        view.get_clear_table_button().click()
        assert _table_rows(presenter) == []
        assert view.get_table_widget().rowCount() == 20
        assert view.get_summary_label().text() == "当前待出库：0 件 · 合计 ¥0.00"

    def test_confirm_export_flow(
        self, retrieval_presenter, inventory_factory, session, opened_paths, ean13_of
    ):
        presenter, rec = retrieval_presenter
        view = presenter.get_view()
        # 空数据
        view.get_output_table_button().click()
        assert rec.has_infobar("warning", "无数据")
        # 添加数据
        inv1 = inventory_factory(item_name="衣", brand="牌", price=10.0, is_sold=0)
        inv2 = inventory_factory(item_name="裤", brand="牌", price=20.0, is_sold=0)
        _scan(presenter, ean13_of(inv1.id))
        _scan(presenter, ean13_of(inv2.id))
        assert len(_table_rows(presenter)) == 2

        # 取消确认
        rec.dialog_result = False
        view.get_output_table_button().click()
        assert list(Path(cfg.get(cfg.retrieval_path)).glob("出库信息*.xlsx")) == []
        session.refresh(inv1)
        assert inv1.is_sold == 0

        # 确认导出
        rec.dialog_result = True
        view.get_output_table_button().click()
        session.refresh(inv1)
        session.refresh(inv2)
        assert inv1.is_sold == 1 and inv1.wave is not None
        assert inv2.is_sold == 1 and inv2.wave is not None
        assert rec.has_infobar("success", "出库成功")
        success_content = rec.last_kind("success")[1]
        assert "数据库写入成功" in success_content
        assert "Excel 导出成功" in success_content
        files = list(Path(cfg.get(cfg.retrieval_path)).glob("出库信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert rows[0] == ("名称", "品牌", "价格", "波次名称", "入库时间", "EAN13")
        assert rows[1][0] == "衣"
        assert rows[2][0] == "裤"
        # 出库成功后始终打开文件夹并选中导出的文件
        assert opened_paths == [str(files[0])]
        assert rec.state_tooltips and rec.finish_tooltips
        # clearContents：行数保留，内容为空
        assert view.get_table_widget().rowCount() == 20
        assert view.get_table_widget().item(0, 0) is None
        assert _table_rows(presenter) == []


def test_retrieval_export_failure_shows_error_dialog_and_keeps_table(
    retrieval_presenter, inventory_factory, ean13_of, monkeypatch
):
    presenter, rec = retrieval_presenter
    view = presenter.get_view()
    inv = inventory_factory(item_name="失败衣", brand="牌", price=10.0, is_sold=0)
    _scan(presenter, ean13_of(inv.id))
    assert len(_table_rows(presenter)) == 1

    def fail_export(_data):
        raise RuntimeError("事务失败")

    monkeypatch.setattr(presenter.get_model(), "export_data", fail_export)
    rec.dialog_result = True
    view.get_output_table_button().click()
    assert rec.error_dialogs
    assert rec.error_dialogs[-1][0] == "出库失败"
    assert "事务失败" in rec.error_dialogs[-1][1]
    assert len(_table_rows(presenter)) == 1
    assert not rec.has_infobar("success", "出库成功")


def test_retrieval_export_opens_folder_and_selects_file_even_when_setting_off(
    retrieval_presenter, inventory_factory, ean13_of, opened_paths
):
    cfg.set(cfg.auto_open_export_folder, False)
    presenter, rec = retrieval_presenter
    view = presenter.get_view()
    inv = inventory_factory(item_name="自动打开衣", brand="牌", price=10.0, is_sold=0)
    _scan(presenter, ean13_of(inv.id))
    rec.dialog_result = True
    view.get_output_table_button().click()
    assert rec.has_infobar("success", "出库成功")
    files = list(Path(cfg.get(cfg.retrieval_path)).glob("出库信息*.xlsx"))
    assert len(files) == 1
    assert opened_paths == [str(files[0])]


def test_retrieval_excel_failure_after_db_write_clears_table(
    retrieval_presenter, inventory_factory, ean13_of, monkeypatch
):
    presenter, rec = retrieval_presenter
    view = presenter.get_view()
    inv = inventory_factory(item_name="已出库衣", brand="牌", price=10.0, is_sold=0)
    _scan(presenter, ean13_of(inv.id))

    def fail_after_db_write(_data):
        raise ExcelExportError(
            "出库数据已经写入数据库，但生成出库 Excel 失败，请勿重复提交。"
        )

    monkeypatch.setattr(presenter.get_model(), "export_data", fail_after_db_write)
    rec.dialog_result = True
    view.get_output_table_button().click()
    assert rec.error_dialogs[-1][0] == "数据库写入成功，Excel 导出失败"
    assert "数据已经写入数据库，请勿重复提交" in rec.error_dialogs[-1][1]
    assert _table_rows(presenter) == []
    assert not rec.has_infobar("success", "出库成功")
