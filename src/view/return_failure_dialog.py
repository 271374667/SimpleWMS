"""退货整批校验失败的明细弹窗。"""

from __future__ import annotations

from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    CaptionLabel,
    MessageBoxBase,
    SubtitleLabel,
)
from qfluentwidgets.components import TableWidget

from src.core.theme import Theme
from src.core.value_object import ReturnFailure


class ReturnFailureDialog(MessageBoxBase):
    """模态展示退货整批校验失败清单的弹窗。

    Attributes:
        TITLE: 弹窗标题。
        COLUMNS: 失败清单表头。
    """

    TITLE: str = "退货校验失败"
    COLUMNS: tuple[str, ...] = ("EAN13", "商品名称", "失败原因")

    def __init__(
        self, failures: list[ReturnFailure], parent: QWidget | None = None
    ) -> None:
        """构建失败明细弹窗。

        Args:
            failures: 未通过整批校验的记录清单。
            parent: 弹窗父控件。
        """
        super().__init__(parent)
        self._failures: list[ReturnFailure] = failures

        self.title_label = SubtitleLabel(self.TITLE, self.widget)
        self.summary_label = CaptionLabel(
            f"共 {len(failures)} 件商品未通过校验，本次退货已整批取消，数据库未做任何修改。"
            "失败行已在退货表格中高亮，关闭本窗口后可核对修改。",
            self.widget,
        )
        self.summary_label.setWordWrap(True)

        self.table = TableWidget(self.widget)
        self.table.setColumnCount(len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.setRowCount(len(failures))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(220)
        self.table.setWordWrap(True)
        self._populate_rows()

        layout = QVBoxLayout()
        layout.setSpacing(Theme.Spacing.S)
        layout.addWidget(self.title_label)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.table, 1)
        self.viewLayout.addLayout(layout)

        self.yesButton.setText("知道了")
        self.cancelButton.hide()
        self.widget.setMinimumWidth(640)
        self.widget.setMinimumHeight(420)

        if failures:
            self.table.selectRow(0)
            first_item = self.table.item(0, 0)
            if first_item is not None:
                self.table.scrollToItem(
                    first_item, QAbstractItemView.ScrollHint.PositionAtTop
                )

    def _populate_rows(self) -> None:
        """填充失败清单并高亮每一行失败记录。"""
        background = QBrush(QColor(Theme.Colors.ERROR_BACKGROUND))
        reason_color = QBrush(QColor(Theme.Colors.ERROR))
        for row, failure in enumerate(self._failures):
            values = (
                failure.ean13,
                failure.item_name or "-",
                failure.reason,
            )
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                item.setBackground(background)
                if column == 2:
                    item.setForeground(reason_color)
                self.table.setItem(row, column, item)
        self.table.resizeRowsToContents()

    def get_table_widget(self) -> TableWidget:
        """获取展示失败清单的表格控件。"""
        return self.table

    def get_failures(self) -> list[ReturnFailure]:
        """获取本弹窗展示的失败记录清单。"""
        return list(self._failures)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    sample = ReturnFailureDialog(
        [
            ReturnFailure(
                ean13="0000000000017",
                item_name="示例商品",
                reason="商品未出库，无法退货",
            ),
            ReturnFailure(ean13="0000000000024", item_name="", reason="商品不存在"),
        ]
    )
    sample.exec()
