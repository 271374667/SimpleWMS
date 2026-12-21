from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QApplication, QWidget
from qfluentwidgets.components import (
    BodyLabel,
    LineEdit,
    PlainTextEdit,
    PrimaryPushButton,
    TableWidget,
    ToolTipFilter,
    TransparentPushButton,
)

from src.component.table_behavior import TableBehavior
from src.core.theme import Theme
from src.core.value_object import ReturnFailure
from src.interface.Ui_return_page import Ui_Form
from src.view.message_base_view import MessageBaseView
from src.view.return_failure_dialog import ReturnFailureDialog


class ReturnView(MessageBaseView):
    """退货页面视图：录入已出库商品的 EAN13 码并展示待退货表格。"""

    def __init__(self) -> None:
        super().__init__()
        self.ui = Ui_Form()
        self.ui.setupUi(self)
        self.setWindowTitle("退货")
        self.setObjectName("return_view")
        self.summary_label = BodyLabel(self)
        self.summary_label.setObjectName("returnSummaryLabel")
        self.summary_label.setText("当前待退货：0 件 · 合计 ¥0.00")
        # 放在右侧工具条与表格之间，便于提交前核对件数与金额
        self.ui.verticalLayout_4.insertWidget(1, self.summary_label)
        self.initialize()

    def get_operation_panel(self) -> QWidget:
        """获取左侧操作面板卡片。"""
        return self.ui.CardWidget

    def get_input_lineedit(self) -> LineEdit:
        """获取退货 EAN13 输入框。"""
        return self.ui.LineEdit

    def get_confirm_return_button(self) -> PrimaryPushButton:
        """获取确认退货按钮。"""
        return self.ui.PushButton

    def get_output_textedit(self) -> PlainTextEdit:
        """获取扫码结果日志输出区。"""
        return self.ui.PlainTextEdit

    def get_delete_current_row_button(self) -> TransparentPushButton:
        """获取删除当前行按钮。"""
        return self.ui.TransparentPushButton_4

    def get_clear_table_button(self) -> TransparentPushButton:
        """获取清空全部按钮。"""
        return self.ui.TransparentPushButton

    def get_submit_table_button(self) -> TransparentPushButton:
        """获取提交退货按钮。"""
        return self.ui.TransparentPushButton_3

    def get_table_widget(self) -> TableWidget:
        """获取待退货表格。"""
        return self.ui.TableWidget_2

    def get_summary_label(self) -> BodyLabel:
        """获取待退货数据汇总标签。"""
        return self.summary_label

    def set_summary_text(self, text: str) -> None:
        """设置待退货数据汇总文字。"""
        self.summary_label.setText(text)

    def _ean13_column(self) -> int:
        """查找退货表格中 EAN13 所在的列索引。"""
        table = self.get_table_widget()
        for column in range(table.columnCount()):
            header_item = table.horizontalHeaderItem(column)
            if header_item is not None and header_item.text() == "EAN13":
                return column
        return -1

    def clear_failure_highlight(self) -> None:
        """清除退货表格中所有失败行的背景高亮。"""
        table = self.get_table_widget()
        empty_brush = QBrush()
        previous_blocked = table.blockSignals(True)
        try:
            for row in range(table.rowCount()):
                for column in range(table.columnCount()):
                    item = table.item(row, column)
                    if item is not None:
                        item.setBackground(empty_brush)
        finally:
            table.blockSignals(previous_blocked)

    def highlight_failed_rows(self, ean13s: list[str]) -> None:
        """高亮未通过校验的商品行，并滚动定位到第一条失败行。

        Args:
            ean13s: 需要高亮的 EAN13 条码列表。
        """
        table = self.get_table_widget()
        self.clear_failure_highlight()
        failed_eans = set(ean13s)
        ean_column = self._ean13_column()
        if not failed_eans or ean_column < 0:
            return

        highlight_brush = QBrush(QColor(Theme.Colors.ERROR_BACKGROUND))
        first_failed_row: int | None = None
        previous_blocked = table.blockSignals(True)
        try:
            for row in range(table.rowCount()):
                ean_item = table.item(row, ean_column)
                if ean_item is None or ean_item.text() not in failed_eans:
                    continue
                if first_failed_row is None:
                    first_failed_row = row
                for column in range(table.columnCount()):
                    item = table.item(row, column)
                    if item is not None:
                        item.setBackground(highlight_brush)
        finally:
            table.blockSignals(previous_blocked)

        if first_failed_row is not None:
            table.selectRow(first_failed_row)
            first_item = table.item(first_failed_row, 0)
            if first_item is not None:
                table.scrollToItem(first_item)

    def show_return_failure_dialog(self, failures: list[ReturnFailure]) -> None:
        """弹出模态窗口展示退货整批校验失败清单。

        Args:
            failures: 未通过校验的记录清单。
        """
        dialog = ReturnFailureDialog(failures, self)
        dialog.exec()

    def initialize(self) -> None:
        """初始化输入框清空按钮、表格列宽策略与控件提示。"""
        self.get_input_lineedit().setClearButtonEnabled(True)
        # 标签列按内容宽度固定，剩余宽度全部分配给输入框，保证 13 位条码完整显示
        self.ui.gridLayout.setColumnStretch(0, 0)
        self.ui.gridLayout.setColumnStretch(1, 1)
        TableBehavior.enable_header_free_resize(self.get_table_widget())
        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))


if __name__ == "__main__":
    app = QApplication([])
    return_view = ReturnView()
    return_view.show()
    app.exec()
