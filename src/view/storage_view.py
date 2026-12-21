from PySide6.QtWidgets import QApplication, QLCDNumber, QWidget
from qfluentwidgets.components import (
    BodyLabel,
    DoubleSpinBox,
    LineEdit,
    PrimaryPushButton,
    PushButton,
    SpinBox,
    SwitchButton,
    TableWidget,
    ToolTipFilter,
    TransparentPushButton,
)

from src.component.auto_switch_input_guard import AutoSwitchInputGuard
from src.component.table_behavior import TableBehavior
from src.interface.Ui_storage_page import Ui_Form
from src.view.message_base_view import MessageBaseView


class StorageView(MessageBaseView):
    AUTO_BATCH_DISABLED_TOOLTIP: str = (
        "已开启自动批次，批次号由系统自动生成；关闭自动批次后可手动填写"
    )

    def __init__(self):
        super().__init__()
        self.ui = Ui_Form()
        self.ui.setupUi(self)

        self.setWindowTitle("存储")
        self.setObjectName("storage_view")
        self.summary_label = BodyLabel(self)
        self.summary_label.setObjectName("storageSummaryLabel")
        self.summary_label.setText("当前待入库：0 件 · 合计 ¥0.00")
        # 放在右侧工具条与表格之间，便于提交前核对件数、金额与批次
        self.ui.verticalLayout_4.insertWidget(1, self.summary_label)
        self.initialize()
        self._batch_input_guard = AutoSwitchInputGuard(
            self.get_auto_switch_button(),
            self.get_batch_spinbox(),
            self.ui.BodyLabel_5,
            self.ui.gridLayout,
            self.AUTO_BATCH_DISABLED_TOOLTIP,
            self,
        )
        self.get_return_switch_button().checkedChanged.connect(
            self._on_return_mode_changed
        )
        self._on_return_mode_changed(self.get_return_switch_button().isChecked())

        # 默认隐藏退货输入框和退货按钮
        self.get_return_lineedit().hide()
        self.get_return_pushbutton().hide()

    def _on_return_mode_changed(self, is_return_mode: bool) -> None:
        """退货模式切换时整体显示或隐藏批次行。

        Args:
            is_return_mode: 是否处于退货模式。
        """
        is_visible = not is_return_mode
        self.ui.BodyLabel_5.setVisible(is_visible)
        self._batch_input_guard.set_visible(is_visible)

    def get_clothes_name_lineedit(self) -> LineEdit:
        return self.ui.LineEdit

    def get_brand_lineedit(self) -> LineEdit:
        return self.ui.LineEdit_2

    def get_price_doublespinbox(self) -> DoubleSpinBox:
        return self.ui.CompactDoubleSpinBox

    def get_batch_spinbox(self) -> SpinBox:
        return self.ui.CompactSpinBox

    def get_print_number_spinbox(self) -> SpinBox:
        return self.ui.CompactSpinBox_2

    def get_auto_switch_button(self) -> SwitchButton:
        return self.ui.SwitchButton

    def get_return_switch_button(self) -> SwitchButton:
        return self.ui.SwitchButton_2

    def get_return_pushbutton(self) -> PushButton:
        return self.ui.PushButton

    def get_return_lineedit(self) -> LineEdit:
        return self.ui.LineEdit_3

    def get_confirm_button(self) -> PrimaryPushButton:
        return self.ui.PrimaryPushButton

    def get_clear_table_button(self) -> TransparentPushButton:
        return self.ui.TransparentPushButton

    def get_save_table_button(self) -> TransparentPushButton:
        return self.ui.TransparentPushButton_3

    def get_delete_current_row_button(self) -> TransparentPushButton:
        return self.ui.TransparentPushButton_4

    def get_table_widget(self) -> TableWidget:
        return self.ui.TableWidget_2

    def get_display_lcd(self) -> QLCDNumber:
        return self.ui.lcdNumber

    def get_summary_label(self) -> BodyLabel:
        """获取待入库数据汇总标签。"""
        return self.summary_label

    def set_summary_text(self, text: str) -> None:
        """设置待入库数据汇总文字。"""
        self.summary_label.setText(text)

    def initialize(self) -> None:
        # 设置输入框可以直接删除
        self.get_clothes_name_lineedit().setClearButtonEnabled(True)
        self.get_brand_lineedit().setClearButtonEnabled(True)
        TableBehavior.enable_header_free_resize(self.get_table_widget())

        for each in self.findChildren(QWidget):
            if each is self.get_batch_spinbox():
                continue
            each.installEventFilter(ToolTipFilter(each, 200))


if __name__ == "__main__":
    app = QApplication([])
    retrieval_view = StorageView()
    retrieval_view.show()
    app.exec()
