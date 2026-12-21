"""StoragePresenter 测试：普通入库与全部按钮交互。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from src.config import cfg
from src.model.excel_export_error import ExcelExportError
from src.presenter import storage_presenter as sp
from src.presenter.storage_presenter import StoragePresenter
from tests.presenters.helpers import ImmediateQThreadWithReturn, MessageRecorder


@pytest.fixture
def storage_presenter(qapp, monkeypatch):
    monkeypatch.setattr(sp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = StoragePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _table_rows(presenter):
    table = presenter.get_view().get_table_widget()
    return [
        [
            table.item(r, c).text() if table.item(r, c) else ""
            for c in range(table.columnCount())
        ]
        for r in range(table.rowCount())
        if any(table.item(r, c) for c in range(table.columnCount()))
    ]


class TestStoragePresenterNormalForm:
    def test_init_state(self, storage_presenter, session):
        presenter, _ = storage_presenter
        view = presenter.get_view()
        assert presenter.get_model() is not None
        assert view.get_auto_switch_button().isChecked() is True
        assert view.get_batch_spinbox().isHidden() is False
        assert view.get_batch_spinbox().isEnabled() is False
        assert view.get_batch_spinbox().toolTip() == view.AUTO_BATCH_DISABLED_TOOLTIP
        assert view.get_display_lcd().value() == int(
            presenter.get_model().get_newest_batch_number()
        )
        from src.common.database.entity import model

        # 初始化只预览批次号，不写入数据库
        assert session.query(model.Batch).count() == 0

    def test_batch_sequence_999_shows_unsupported_error(
        self, qapp, monkeypatch, batch_factory, session
    ):
        from datetime import date as real_date

        import src.common.database.service.get_attribute_service as attr_mod
        from src.common.database.entity import model

        class FakeDate(real_date):
            @classmethod
            def today(cls):
                return real_date(2026, 12, 15)

        monkeypatch.setattr(attr_mod, "date", FakeDate)
        monkeypatch.setattr(sp, "QThreadWithReturn", ImmediateQThreadWithReturn)
        batch_factory("202612999", created_time=datetime(2026, 12, 10, 10, 0, 0))
        presenter = StoragePresenter()
        rec = MessageRecorder()
        rec.attach(presenter.get_view())
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(10.0)
        view.get_confirm_button().click()
        assert rec.has_infobar("error", "批次号已达上限")
        assert "不支持" in rec.last_kind("error")[1]
        assert _table_rows(presenter) == []
        assert session.query(model.Batch).count() == 1

    def test_confirm_form_validation_branches(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        # 名称为空
        view.get_confirm_button().click()
        assert rec.has_infobar("warning", "衣服名称为空！")
        # 品牌为空
        view.get_clothes_name_lineedit().setText("衣")
        view.get_confirm_button().click()
        assert rec.has_infobar("warning", "品牌为空！")
        # 价格为 0
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(0)
        view.get_confirm_button().click()
        assert rec.has_infobar("warning", "价格不能为零或者空！")
        assert _table_rows(presenter) == []

    def test_confirm_auto_batch_adds_rows(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(12.5)
        view.get_print_number_spinbox().setValue(3)
        view.get_confirm_button().click()
        rows = _table_rows(presenter)
        assert len(rows) == 3
        now = datetime.now()
        expected_serial = f"{now.year}{now.month:02d}001"
        assert all(row == ["衣", "牌", "12.5", expected_serial] for row in rows)

    def test_confirm_manual_batch_valid_and_too_large(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(5.0)
        view.get_print_number_spinbox().setValue(1)
        # 关闭自动批次后批次输入框保持显示并恢复可编辑
        view.get_auto_switch_button().setChecked(False)
        assert view.get_batch_spinbox().isHidden() is False
        assert view.get_batch_spinbox().isEnabled() is True
        assert "进货批次" in view.get_batch_spinbox().toolTip()
        latest = presenter.get_model().get_newest_batch_number()
        view.get_batch_spinbox().setValue(latest + 1)
        view.get_confirm_button().click()
        now = datetime.now()
        expected = f"{now.year}{now.month:02d}{latest + 1:03d}"
        rows = _table_rows(presenter)
        assert len(rows) == 1
        assert rows[0][3] == expected

        # 通过阻断信号强制输入超过最新的批次号，触发确认按钮校验分支
        view.get_batch_spinbox().blockSignals(True)
        view.get_batch_spinbox().setValue(latest + 5)
        view.get_batch_spinbox().blockSignals(False)
        view.get_confirm_button().click()
        assert rec.has_infobar("warning", "批次过大!")
        assert len(_table_rows(presenter)) == 1

    def test_batch_spinbox_value_changed_clamps(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        latest = presenter.get_model().get_newest_batch_number()
        # 合法值不提示
        view.get_batch_spinbox().setValue(latest + 1)
        assert rec.has_infobar("warning", "批次过大!") is False
        # 非法值提示并回退到最新 + 1
        view.get_batch_spinbox().setValue(latest + 10)
        assert rec.has_infobar("warning", "批次过大!")
        assert view.get_batch_spinbox().value() == latest + 1


class TestStoragePresenterTableActionsAndExport:
    def test_delete_clear_buttons_and_branches(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        # 未选中行删除：只提示警告，不再额外触发错误的清除完成提示
        view.get_delete_current_row_button().click()
        assert rec.has_infobar("warning", "没有选中任何行！")
        assert rec.finish_tooltips == []

        # 添加行后取消删除
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(1.0)
        view.get_print_number_spinbox().setValue(2)
        view.get_confirm_button().click()
        assert len(_table_rows(presenter)) == 2

        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = False
        view.get_delete_current_row_button().click()
        assert len(_table_rows(presenter)) == 2
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert len(_table_rows(presenter)) == 1

        # 清空全部：取消与确认
        rec.dialog_result = False
        view.get_clear_table_button().click()
        assert len(_table_rows(presenter)) == 1
        rec.dialog_result = True
        view.get_clear_table_button().click()
        assert _table_rows(presenter) == []
        assert view.get_table_widget().rowCount() == 20

    def test_normal_export_flow(self, storage_presenter, session, opened_paths):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        # 空数据
        view.get_save_table_button().click()
        assert rec.has_infobar("warning", "没有数据！")

        view.get_clothes_name_lineedit().setText("导出衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(9.5)
        view.get_print_number_spinbox().setValue(2)
        view.get_confirm_button().click()

        # 取消确认
        rec.dialog_result = False
        view.get_save_table_button().click()
        files_before = list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))
        assert files_before == []

        # 确认导出
        rec.dialog_result = True
        view.get_save_table_button().click()
        from src.common.database.entity import model

        assert session.query(model.Inventory).count() == 2
        assert rec.has_infobar("success", "入库成功")
        success_content = rec.last_kind("success")[1]
        assert "数据库写入成功" in success_content
        assert "Excel 导出成功" in success_content
        assert _table_rows(presenter) == []
        files = list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert rows[0] == (
            "EAN13",
            "名称",
            "品牌",
            "价格",
            "批次名",
            "批次序号",
            "批次创建时间",
        )
        assert rows[1][1] == "导出衣"
        # 入库成功后始终打开文件夹并选中导出的文件
        assert opened_paths == [str(files[0])]
        assert rec.state_tooltips and rec.finish_tooltips


class TestStoragePresenterProductionEnhancements:
    def test_normalize_trim_and_history_brand_case(
        self, qapp, storage_presenter, inventory_factory
    ):
        inventory_factory(item_name="运动鞋", brand="NIKE", price=199.0)
        presenter, rec = storage_presenter
        view = presenter.get_view()
        # 重新加载历史商品联想
        presenter._load_product_history()
        assert view.get_clothes_name_lineedit().completer() is not None
        assert view.get_brand_lineedit().completer() is not None

        view.get_clothes_name_lineedit().setText("  运动鞋  ")
        view.get_brand_lineedit().setText(" nike ")
        view.get_price_doublespinbox().setValue(0)
        presenter._on_name_editing_finished()
        # 名称唯一匹配时自动带出品牌与价格
        assert view.get_clothes_name_lineedit().text() == "运动鞋"
        assert view.get_brand_lineedit().text() == "NIKE"
        assert view.get_price_doublespinbox().value() == 199.0

        view.get_brand_lineedit().setText("  nike  ")
        view.get_price_doublespinbox().setValue(150.0)
        view.get_confirm_button().click()
        rows = _table_rows(presenter)
        assert rows[-1] == ["运动鞋", "NIKE", "150.0", rows[-1][3]]

    def test_name_and_brand_completer_activated_callbacks(
        self, qapp, storage_presenter, inventory_factory
    ):
        inventory_factory(item_name="外套", brand="Adidas", price=299.0)
        inventory_factory(item_name="外套", brand="李宁", price=259.0)
        presenter, _ = storage_presenter
        presenter._load_product_history()
        view = presenter.get_view()

        # 同名多品牌：选择名称时取最近一条，编辑结束不自动猜品牌
        presenter._on_name_activated("外套")
        assert view.get_brand_lineedit().text() == "李宁"
        assert view.get_price_doublespinbox().value() == 259.0

        view.get_brand_lineedit().setText("")
        view.get_price_doublespinbox().setValue(0)
        presenter._on_name_editing_finished()
        assert view.get_brand_lineedit().text() == ""
        assert view.get_price_doublespinbox().value() == 0

        # 选择品牌时按当前名称带出对应价格
        view.get_clothes_name_lineedit().setText("外套")
        presenter._on_brand_activated("adidas")
        assert view.get_brand_lineedit().text() == "Adidas"
        assert view.get_price_doublespinbox().value() == 299.0

        # 品牌编辑结束时统一大小写
        view.get_brand_lineedit().setText("  adidas ")
        presenter._on_brand_editing_finished()
        assert view.get_brand_lineedit().text() == "Adidas"

    def test_summary_label_and_confirm_dialog_content(self, storage_presenter, session):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        assert "0 件" in view.get_summary_label().text()

        view.get_clothes_name_lineedit().setText("汇总衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(12.5)
        view.get_print_number_spinbox().setValue(3)
        view.get_confirm_button().click()
        summary = view.get_summary_label().text()
        assert "3 件" in summary
        assert "¥37.50" in summary
        assert "批次" in summary

        rec.dialog_result = False
        view.get_save_table_button().click()
        assert rec.dialogs
        title, content = rec.dialogs[-1]
        assert title == "确认添加?"
        assert "本次将入库 3 件" in content
        assert "合计金额 ¥37.50" in content

        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert "2 件" in view.get_summary_label().text()
        view.get_clear_table_button().click()
        assert "0 件" in view.get_summary_label().text()

    def test_enter_in_name_field_confirms_and_focus_returns(self, storage_presenter):
        presenter, _ = storage_presenter
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("回车衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(9.0)
        view.get_clothes_name_lineedit().returnPressed.emit()
        assert len(_table_rows(presenter)) == 1
        assert _table_rows(presenter)[0][0] == "回车衣"

    def test_normal_export_failure_shows_error_dialog_and_keeps_table(
        self, storage_presenter, monkeypatch
    ):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("失败衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(10.0)
        view.get_confirm_button().click()

        def fail_export(_data):
            raise RuntimeError("数据库写入失败：磁盘已满")

        monkeypatch.setattr(presenter.get_model(), "export_data", fail_export)
        rec.dialog_result = True
        view.get_save_table_button().click()
        assert rec.error_dialogs
        assert rec.error_dialogs[-1][0] == "入库失败"
        assert "磁盘已满" in rec.error_dialogs[-1][1]
        assert len(_table_rows(presenter)) == 1
        assert not rec.has_infobar("success", "入库成功")

    def test_normal_export_opens_folder_and_selects_file_even_when_setting_off(
        self, storage_presenter, opened_paths
    ):
        # 即使“导出后自动打开文件夹”开关为关闭，入库仍会打开并选中导出文件
        cfg.set(cfg.auto_open_export_folder, False)
        presenter, rec = storage_presenter
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("自动打开衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(10.0)
        view.get_print_number_spinbox().setValue(1)
        view.get_confirm_button().click()
        rec.dialog_result = True
        view.get_save_table_button().click()
        assert rec.has_infobar("success", "入库成功")
        files = list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))
        assert len(files) == 1
        assert opened_paths == [str(files[0])]

    def test_excel_failure_after_db_write_clears_table_and_warns(
        self, storage_presenter, monkeypatch
    ):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("已写入衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(10.0)
        view.get_confirm_button().click()

        def fail_after_db_write(_data):
            raise ExcelExportError(
                "数据已经写入数据库，但生成入库 Excel 失败，请勿重复提交。"
            )

        monkeypatch.setattr(presenter.get_model(), "export_data", fail_after_db_write)
        rec.dialog_result = True
        view.get_save_table_button().click()
        assert rec.error_dialogs[-1][0] == "数据库写入成功，Excel 导出失败"
        assert "数据已经写入数据库，请勿重复提交" in rec.error_dialogs[-1][1]
        assert _table_rows(presenter) == []
        assert not rec.has_infobar("success", "入库成功")
