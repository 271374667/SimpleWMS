"""StoragePresenter 测试：普通入库、退货模式与全部按钮交互。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from src.config import cfg
from src.core.dict_typing import ReStorageDict, StorageDict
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
        assert view.get_return_lineedit().isHidden() is True
        assert view.get_return_pushbutton().isHidden() is True
        assert view.get_display_lcd().value() == int(
            presenter.get_model().get_newest_batch_number()
        )
        from src.common.database.entity import model

        # 初始化只预览批次号，不写入数据库
        assert session.query(model.Batch).count() == 0

    def test_confirm_blocked_in_return_mode(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        rec.dialog_result = True
        view.get_return_switch_button().setChecked(True)
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(10.0)
        view.get_confirm_button().click()
        assert rec.has_infobar("warning", "当前为退货模式")
        assert _table_rows(presenter) == []

    def test_return_input_blocked_in_normal_mode(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        view.get_return_lineedit().setText("0000000000017")
        view.get_return_lineedit().returnPressed.emit()
        assert rec.has_infobar("warning", "当前不是退货模式")
        assert _table_rows(presenter) == []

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


class TestStoragePresenterReturnMode:
    def test_return_mode_toggle_confirm_and_cancel(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        switch = view.get_return_switch_button()

        rec.dialog_result = True
        switch.setChecked(True)
        assert view.get_table_widget().columnCount() == 8
        assert presenter._table_handler._headers == list(
            ReStorageDict.__annotations__.keys()
        )
        assert rec.has_infobar("success", "切换模式成功!")
        assert view.get_return_lineedit().isHidden() is False
        assert view.get_return_pushbutton().isHidden() is False
        assert view.get_confirm_button().isHidden() is True
        assert view.get_batch_spinbox().isHidden() is True
        assert view.get_batch_spinbox().parentWidget().isHidden() is True
        assert view.ui.BodyLabel_5.isHidden() is True

        # 关闭退货模式（走取消切换分支）
        rec.dialog_results.clear()
        switch.setChecked(False)
        assert view.get_table_widget().columnCount() == 4
        assert presenter._table_handler._headers == list(
            StorageDict.__annotations__.keys()
        )
        assert rec.has_infobar("info", "取消切换模式")
        assert view.get_batch_spinbox().isHidden() is False
        assert view.get_batch_spinbox().parentWidget().isHidden() is False
        assert view.ui.BodyLabel_5.isHidden() is False
        assert view.get_batch_spinbox().isEnabled() is False

        # 开启时取消确认框
        rec.dialog_result = False
        switch.setChecked(True)
        assert switch.isChecked() is False
        assert view.get_table_widget().columnCount() == 4
        assert rec.has_infobar("info", "取消切换模式")

    def test_return_input_validations_and_add_rows(
        self, storage_presenter, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        rec.dialog_result = True
        view.get_return_switch_button().setChecked(True)

        line = view.get_return_lineedit()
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
        view.get_return_pushbutton().click()
        assert rec.has_infobar("warning", "输入商品出错")

        # 未售出商品也不可退货
        wave = wave_factory("20240101001", wave_name="2024年01月01日第001波")
        unsold = inventory_factory(item_name="未售衣", batch=None, is_sold=0)
        line.setText(ean13_of(unsold.id))
        view.get_return_pushbutton().click()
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
        # 表格已存在重复
        line.setText(sold_ean)
        view.get_return_pushbutton().click()
        assert rec.has_infobar("warning", "商品已经存在")
        # 再添加另一件已售出商品，覆盖“已有行不匹配”的循环分支
        sold2 = inventory_factory(
            item_name="退货衣2", brand="牌", price=20.0, is_sold=1, return_times=0
        )
        line.setText(ean13_of(sold2.id))
        view.get_return_pushbutton().click()
        assert len(_table_rows(presenter)) == 2

    def test_return_export_flow(
        self,
        storage_presenter,
        inventory_factory,
        wave_factory,
        ean13_of,
        session,
        opened_paths,
    ):
        presenter, rec = storage_presenter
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
        view.get_return_switch_button().setChecked(True)
        view.get_return_lineedit().setText(ean13_of(sold.id))
        view.get_return_lineedit().returnPressed.emit()

        view.get_save_table_button().click()
        session.refresh(sold)
        assert sold.is_sold == 0
        assert sold.return_times == 2
        assert sold.wave is None
        assert rec.has_infobar(
            "success", "修改成功！", "1条数据已经成功同步至数据库中!"
        )
        assert _table_rows(presenter) == []
        files = list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx"))
        assert len(files) == 1
        assert opened_paths
        assert rec.state_tooltips and rec.finish_tooltips

    def test_return_export_empty_and_cancel(self, storage_presenter):
        presenter, rec = storage_presenter
        view = presenter.get_view()
        rec.dialog_result = True
        view.get_return_switch_button().setChecked(True)
        # 空表格
        view.get_save_table_button().click()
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
        view.get_save_table_button().click()
        assert list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx")) == []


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
        assert rec.has_infobar("success", "导出成功！")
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
        assert opened_paths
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
        assert not rec.has_infobar("success", "导出成功！")
