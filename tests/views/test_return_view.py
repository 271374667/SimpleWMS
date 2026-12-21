"""ReturnView 测试：控件获取、表格列宽策略与初始状态。"""

from __future__ import annotations

from PySide6.QtWidgets import QHeaderView, QTableWidgetItem
from qfluentwidgets.components import PrimaryPushButton

from src.component.table_behavior import TableBehavior
from src.core.theme import Theme
from src.core.value_object import ReturnFailure
from src.view.return_failure_dialog import ReturnFailureDialog
from src.view.return_view import ReturnView


class TestReturnView:
    def test_getters_and_table_settings(self, qapp):
        view = ReturnView()
        assert view.get_operation_panel() is view.ui.CardWidget
        assert view.ui.BodyLabel_2.text() == "EAN13"
        assert view.ui.BodyLabel_3.wordWrap() is True
        assert view.get_input_lineedit().placeholderText() == "输入EAN13码"
        assert view.get_input_lineedit().isClearButtonEnabled()
        assert isinstance(view.get_confirm_return_button(), PrimaryPushButton)
        assert view.get_output_textedit().isReadOnly() is True
        assert view.get_output_textedit().placeholderText() == (
            "您的扫码结果显示在这里(无论是否成功添加都会在这里显示值)"
        )
        assert view.ui.gridLayout.columnStretch(0) == 0
        assert view.ui.gridLayout.columnStretch(1) == 1
        assert view.get_delete_current_row_button() is not None
        assert view.get_clear_table_button() is not None
        assert view.get_submit_table_button() is not None
        assert view.get_summary_label() is not None
        assert view.get_summary_label().text() == "当前待退货：0 件 · 合计 ¥0.00"
        view.set_summary_text("当前待退货：2 件 · 合计 ¥20.00")
        assert view.get_summary_label().text() == "当前待退货：2 件 · 合计 ¥20.00"

        table = view.get_table_widget()
        assert table.rowCount() == 20
        assert table.columnCount() == 8
        header_items = [table.horizontalHeaderItem(i) for i in range(8)]
        assert all(item is not None for item in header_items)
        headers = [item.text() for item in header_items if item is not None]
        assert headers == [
            "名称",
            "品牌",
            "价格",
            "入库时间",
            "退货次数",
            "批次号",
            "波次号",
            "EAN13",
        ]
        header = table.horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert header.stretchLastSection() is False
        assert header.minimumSectionSize() == TableBehavior.MIN_SECTION_WIDTH
        header.resizeSection(0, 1)
        assert header.sectionSize(0) == TableBehavior.MIN_SECTION_WIDTH

    def test_highlight_and_clear_failed_rows(self, qapp):
        view = ReturnView()
        table = view.get_table_widget()
        eans = ("0000000000017", "0000000000024")
        for column in range(table.columnCount()):
            table.setItem(0, column, QTableWidgetItem(""))
            table.setItem(1, column, QTableWidgetItem(""))
        table.item(0, 7).setText(eans[0])
        table.item(1, 7).setText(eans[1])

        view.highlight_failed_rows([eans[1]])
        error_color = Theme.Colors.ERROR_BACKGROUND.lower()
        assert table.item(1, 0).background().color().name() == error_color
        assert table.item(0, 0).background().color().name() != error_color
        assert table.currentRow() == 1

        view.clear_failure_highlight()
        assert table.item(1, 0).background().color().name() != error_color


class TestReturnFailureDialog:
    def test_dialog_lists_highlighted_failures_with_reasons(self, qapp):
        failures = [
            ReturnFailure(
                ean13="0000000000017",
                item_name="未出库衣",
                reason="商品未出库，无法退货",
            ),
            ReturnFailure(ean13="0000000000024", item_name="", reason="商品不存在"),
        ]
        view = ReturnView()
        dialog = ReturnFailureDialog(failures, view)
        table = dialog.get_table_widget()
        assert dialog.get_failures() == failures
        assert dialog.yesButton.text() == "知道了"
        assert dialog.cancelButton.isHidden()
        assert table.rowCount() == 2
        assert table.columnCount() == 3
        assert table.item(0, 0).text() == "0000000000017"
        assert table.item(0, 1).text() == "未出库衣"
        assert table.item(0, 2).text() == "商品未出库，无法退货"
        assert table.item(1, 1).text() == "-"
        assert table.item(1, 2).text() == "商品不存在"
        error_color = Theme.Colors.ERROR_BACKGROUND.lower()
        assert table.item(0, 0).background().color().name() == error_color
        assert table.item(1, 0).background().color().name() == error_color
        assert (
            table.item(0, 2).foreground().color().name() == Theme.Colors.ERROR.lower()
        )
        assert "整批取消" in dialog.summary_label.text()
