"""ReturnView 测试：控件获取、表格列宽策略与初始状态。"""

from __future__ import annotations

from PySide6.QtWidgets import QHeaderView
from qfluentwidgets.components import PrimaryPushButton

from src.component.table_behavior import TableBehavior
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
