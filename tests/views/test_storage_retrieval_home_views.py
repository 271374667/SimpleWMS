"""StorageView、RetrievalView、HomeView 测试。"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QGridLayout, QHeaderView, QLabel
from qfluentwidgets.components import PrimaryPushButton

from src.component.table_behavior import TableBehavior
from src.view.home_view import HomeView
from src.view.retrieval_view import RetrievalView
from src.view.return_view import ReturnView
from src.view.storage_view import StorageView


def test_operation_pages_layout_alignment(qapp):
    """入库/出库/退货三个页面的 Header、操作面板、汇总条与表格位置保持完全一致。"""
    storage = StorageView()
    retrieval = RetrievalView()
    return_page = ReturnView()
    views = (storage, retrieval, return_page)
    panel_width = retrieval.get_operation_panel().sizeHint().width()
    for view in views:
        view.get_operation_panel().setFixedWidth(panel_width)
        view.resize(1100, 800)
        view.show()
    qapp.processEvents()

    headers = (
        storage.ui.SimpleCardWidget,
        retrieval.ui.SimpleCardWidget_2,
        return_page.ui.SimpleCardWidget,
    )
    assert len({header.height() for header in headers}) == 1
    assert len({view.get_operation_panel().geometry().getRect() for view in views}) == 1
    assert len({view.get_summary_label().geometry().getRect() for view in views}) == 1
    assert len({view.get_table_widget().geometry().getRect() for view in views}) == 1

    # 操作面板内部边距与控件间距统一后，主按钮与输入框右边缘应完全对齐
    buttons = (
        storage.get_confirm_button(),
        retrieval.get_confirm_input_button(),
        return_page.get_confirm_return_button(),
    )
    inputs = (
        storage.get_clothes_name_lineedit(),
        retrieval.get_input_lineedit(),
        return_page.get_input_lineedit(),
    )
    panel_width = retrieval.get_operation_panel().width()
    assert len({(button.x(), button.width()) for button in buttons}) == 1
    for view, button, input_widget in zip(views, buttons, inputs):
        assert button.x() == 16
        assert button.x() + button.width() == panel_width - 16
        assert input_widget.x() + input_widget.width() == panel_width - 16

    # 出库与退货的日志输出区都应撑满操作面板剩余高度，底部留白一致
    log_bottom_gaps = []
    for view in (retrieval, return_page):
        panel = view.get_operation_panel()
        log = view.get_output_textedit()
        log_bottom_gaps.append(panel.height() - (log.y() + log.height()))
    assert log_bottom_gaps[0] == log_bottom_gaps[1] == 16
    for view in views:
        view.close()


class TestStorageView:
    @staticmethod
    def _grid_label_text(layout: QGridLayout, row: int, column: int) -> str:
        item = layout.itemAtPosition(row, column)
        assert item is not None
        widget = item.widget()
        assert isinstance(widget, QLabel)
        return widget.text()

    def test_getters_and_initial_visibility(self, qapp):
        view = StorageView()
        assert view.get_operation_panel() is view.ui.CardWidget
        assert view.get_clothes_name_lineedit().isClearButtonEnabled()
        assert view.get_brand_lineedit().isClearButtonEnabled()
        assert view.get_price_doublespinbox() is not None
        batch_spinbox = view.get_batch_spinbox()
        assert batch_spinbox is not None
        assert batch_spinbox.isHidden() is False
        assert batch_spinbox.isEnabled() is False
        assert batch_spinbox.toolTip() == StorageView.AUTO_BATCH_DISABLED_TOOLTIP
        grid = view.ui.gridLayout
        assert self._grid_label_text(grid, 3, 0) == "商品数量"
        assert self._grid_label_text(grid, 4, 0) == "批次"
        assert self._grid_label_text(grid, 5, 0) == "自动批次"
        auto_switch = view.get_auto_switch_button()
        assert auto_switch.isChecked() is True
        auto_switch.setChecked(False)
        assert batch_spinbox.isEnabled() is True
        assert batch_spinbox.isHidden() is False
        assert "进货批次" in batch_spinbox.toolTip()
        auto_switch.setChecked(True)
        assert batch_spinbox.isEnabled() is False
        assert batch_spinbox.toolTip() == StorageView.AUTO_BATCH_DISABLED_TOOLTIP
        assert view.get_print_number_spinbox() is not None
        assert view.get_auto_switch_button() is not None
        assert view.get_confirm_button() is not None
        assert view.get_clear_table_button() is not None
        assert view.get_save_table_button() is not None
        assert view.get_delete_current_row_button() is not None
        assert view.get_table_widget() is not None
        assert view.get_display_lcd() is not None
        assert view.get_summary_label() is not None
        assert "0 件" in view.get_summary_label().text()
        view.set_summary_text("测试汇总")
        assert view.get_summary_label().text() == "测试汇总"
        header = view.get_table_widget().horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert header.stretchLastSection() is False
        assert header.minimumSectionSize() == TableBehavior.MIN_SECTION_WIDTH
        header.resizeSection(0, 1)
        assert header.sectionSize(0) == TableBehavior.MIN_SECTION_WIDTH


class TestRetrievalView:
    def test_getters_and_legacy_table_methods(self, qapp):
        view = RetrievalView()
        assert view.get_operation_panel() is view.ui.SimpleCardWidget_3
        assert view.get_is_repeat_switch_button() is not None
        wave_spinbox = view.get_wave_spinbox()
        assert wave_spinbox is not None
        assert wave_spinbox.isHidden() is False
        assert wave_spinbox.isEnabled() is False
        assert wave_spinbox.toolTip() == RetrievalView.AUTO_WAVE_DISABLED_TOOLTIP
        auto_wave_switch = view.get_auto_wave_switch_button()
        assert auto_wave_switch.isChecked() is True
        auto_wave_switch.setChecked(False)
        assert wave_spinbox.isEnabled() is True
        assert wave_spinbox.isHidden() is False
        assert "出货波次" in wave_spinbox.toolTip()
        auto_wave_switch.setChecked(True)
        assert wave_spinbox.isEnabled() is False
        assert wave_spinbox.toolTip() == RetrievalView.AUTO_WAVE_DISABLED_TOOLTIP
        assert view.get_input_lineedit().isClearButtonEnabled()
        assert view.ui.BodyLabel_6.text() == "EAN13"
        assert isinstance(view.get_confirm_input_button(), PrimaryPushButton)
        assert view.get_output_textedit() is not None
        assert view.get_summary_label().text() == "当前待出库：0 件 · 合计 ¥0.00"
        view.set_summary_text("测试汇总")
        assert view.get_summary_label().text() == "测试汇总"
        assert view.get_delete_current_row_button() is not None
        assert view.get_clear_table_button() is not None
        assert view.get_output_table_button() is not None
        assert view.get_display_lcd() is not None
        assert view.get_table_widget().rowCount() == 18
        assert view.get_table_widget().columnCount() == 6
        header = view.get_table_widget().horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert header.stretchLastSection() is False
        assert header.minimumSectionSize() == TableBehavior.MIN_SECTION_WIDTH
        header.resizeSection(0, 1)
        assert header.sectionSize(0) == TableBehavior.MIN_SECTION_WIDTH
        assert view.get_auto_wave_switch_button() is not None

        # 空表格 get_data 返回空
        assert view.get_data() == []
        # 添加两行到前两个空位
        view.add_table_row(
            "衣", "牌", 10.5, "波次A", datetime(2024, 1, 1, 12, 0), "0000000000017"
        )
        view.add_table_row(
            "裤", "牌", 20.0, "波次B", datetime(2024, 1, 2, 12, 30), "0000000000024"
        )
        assert not view.is_row_empty(0)
        assert not view.is_row_empty(1)
        assert view.is_row_empty(2)
        assert view.get_row_values(0) == [
            "衣",
            "牌",
            "10.5",
            "波次A",
            "2024-01-01 12:00",
            "0000000000017",
        ]
        data = view.get_data()
        assert data == [
            ("衣", "牌", 10.5, "波次A", "2024-01-01 12:00", "0000000000017"),
            ("裤", "牌", 20.0, "波次B", "2024-01-02 12:30", "0000000000024"),
        ]
        # 完全空行被 get_data 跳过（现有实现不会跳过部分空行）
        assert view.is_row_empty(2) is True
        assert len(view.get_data()) == 2


class TestHomeView:
    def test_brand_chart_render_mask_syncs_and_reveals_on_ready_title(
        self, qapp, monkeypatch
    ):
        view = HomeView()
        web_view = view.get_brand_chart_view()
        mask = view._render_mask
        assert mask is not None
        assert not mask.isHidden()
        monkeypatch.setattr(view, "_request_frame_ready", lambda: None)
        view.show()
        qapp.processEvents()
        assert mask.geometry() == web_view.rect()
        view._is_waiting_for_frame = True
        view._ready_token = "test-ready"
        view._on_title_changed("test-ready")
        assert mask.isHidden()
        view.close()

    def test_brand_chart_skips_duplicate_html_reload(self, qapp, monkeypatch):
        view = HomeView()
        calls: list[str] = []
        monkeypatch.setattr(
            view.get_brand_chart_view(), "setHtml", lambda html: calls.append(html)
        )
        view.set_brand_retrieval_chart("<html>a</html>", 5)
        view.set_brand_retrieval_chart("<html>a</html>", 5)
        assert calls == ["<html>a</html>"]
        assert view.get_brand_chart_title_label().text() == "本月出库品牌 TOP 5"

        view.set_brand_retrieval_chart("<html>b</html>", 10)
        assert calls == ["<html>a</html>", "<html>b</html>"]
        assert view.get_brand_chart_title_label().text() == "本月出库品牌 TOP 10"

    def test_all_card_and_label_getters(self, qapp):
        view = HomeView()
        for getter in [
            "get_current_batch_card",
            "get_current_batch_label",
            "get_all_batch_card",
            "get_all_batch_label",
            "get_current_wave_card",
            "get_current_wave_label",
            "get_all_wave_card",
            "get_all_wave_label",
            "get_current_item_quantity_card",
            "get_current_item_quantity_label",
            "get_all_item_quantity_card",
            "get_all_item_quantity_label",
            "get_current_money_card",
            "get_current_money_label",
            "get_all_money_card",
            "get_all_money_label",
            "get_current_storage_card",
            "get_current_storage_label",
            "get_all_storage_card",
            "get_all_storage_label",
            "get_current_retrieval_card",
            "get_current_retrieval_label",
            "get_all_retrieval_card",
            "get_all_retrieval_label",
            "get_flush_tool_button",
            "get_total_inbound_value_label",
            "get_current_inventory_value_label",
            "get_monthly_inbound_value_label",
            "get_monthly_outbound_value_label",
            "get_brand_chart_title_label",
            "get_brand_chart_view",
        ]:
            assert getattr(view, getter)() is not None
