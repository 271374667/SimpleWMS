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
from src.interface.Ui_return_page import Ui_Form
from src.view.message_base_view import MessageBaseView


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
