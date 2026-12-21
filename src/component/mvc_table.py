from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional, Tuple

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets.components import TableView

from src.component.column_elide_delegate import ColumnElideDelegate
from src.component.table_behavior import TableBehavior
from src.core.theme import Theme


class MVCTableModel(QAbstractTableModel):
    # 用户尝试修改单元格时发出，用于播放报错音效并恢复原值
    edit_rejected = Signal()

    def __init__(
        self, data: Optional[List] = None, headers: Optional[List[str]] = None
    ):
        super().__init__()
        # 因为要分页,所以一个是所有数据,一个是当前显示的数据
        # 在排序和显示的时候,只对当前显示的数据进行排序和现实
        self._data: list[dataclass] = data or []
        self._headers: list[str] = headers or []

    def rowCount(self, parent=None) -> int:
        return len(self._data)

    def columnCount(self, parent=None) -> int:
        return len(self._headers)

    def get_data(self) -> list[dataclass]:
        return self._data

    def set_data(self, data: list[dataclass]) -> None:
        self._data = data

    def data(self, index, role=Qt.DisplayRole):
        """
        重写data方法，用于显示数据,这里因为datetime和date和int类型无法直接显示，所以需要转换为str
        """
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            value = getattr(self._data[index.row()], self._headers[index.column()])
            if isinstance(value, date):
                return value.strftime("%Y-%m-%d")
            elif isinstance(value, datetime):
                return value.strftime("%Y-%m-%d %H:%M:%S")
            elif isinstance(value, int):
                return str(value)
            else:
                return value

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        """允许单元格进入编辑状态以便选中文本复制。

        Args:
            index: 单元格索引。

        Returns:
            包含可编辑标记的单元格标志；无效索引返回无标志。
        """
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return super().flags(index) | Qt.ItemFlag.ItemIsEditable

    def setData(
        self,
        index: QModelIndex,
        value: object,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        """拒绝修改单元格数值，并通知外部播放报错音效。

        Args:
            index: 单元格索引。
            value: 编辑器提交的新数值。
            role: 数据角色，仅处理 ``EditRole``。

        Returns:
            新值与当前显示文本一致时返回 ``True``；尝试修改时保持原值并返回 ``False``。
        """
        if not index.isValid() or role != Qt.ItemDataRole.EditRole:
            return False
        current_value = self.data(index, Qt.ItemDataRole.DisplayRole)
        current_text = "" if current_value is None else str(current_value)
        new_text = "" if value is None else str(value)
        if new_text == current_text:
            return True
        # 数据不可修改：发出拒绝信号并刷新单元格，视图会重新显示原始数值
        self.edit_rejected.emit()
        self.dataChanged.emit(
            index,
            index,
            [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole],
        )
        return False

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self._headers[section]

    def set_header(self, headers: List[str]) -> None:
        self._headers = headers
        self.headerDataChanged.emit(Qt.Horizontal, 0, self.columnCount())

    def add_row(self, row: dataclass) -> None:
        self.beginInsertRows(QModelIndex(), self.rowCount(), self.rowCount())
        self._data.append(row)
        self.endInsertRows()

    def clear(self):
        self.beginResetModel()
        self._data.clear()
        self.endResetModel()

    def sort(self, column: int, order: Qt.SortOrder = Qt.AscendingOrder) -> None:
        """排序

        经过自定义现在支持int、str、datetime、date类型的排序,str类型按照两个属性进行排序: 长度和字典序排序
        """
        self.layoutAboutToBeChanged.emit()

        def sort_key(item):
            value = getattr(item, self._headers[column])

            if isinstance(value, int):
                return value
            elif isinstance(value, str):
                return len(value), value
            elif isinstance(value, (datetime, date)):
                return value.toordinal()
            else:
                return value

        self._data.sort(key=sort_key, reverse=(order == Qt.DescendingOrder))
        self.layoutChanged.emit()

    def __getitem__(self, index):
        return self._data[index]

    def __setitem__(self, index, value) -> None:
        self._data[index] = value
        self.dataChanged.emit(
            self.createIndex(index, 0), self.createIndex(index, self.columnCount())
        )


class MVCTableView(TableView):
    columnSortChanged = Signal(str, Qt.SortOrder)  # 被点击的列名和排序方式

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        TableBehavior.enable_header_free_resize(self)
        self.horizontalHeader().setSortIndicatorShown(True)
        self.horizontalHeader().sortIndicatorChanged.connect(self.sortByColumn)
        # 允许单个单元格选择与复制；单击/双击/按键可进入编辑框选中文本
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )

    def set_header(self, headers: list[str]):
        if model := self.model():
            model.set_header(headers)

    def set_model(self, model):
        self.setModel(model)

    def sortByColumn(self, logicalIndex, order):
        self.model().sort(logicalIndex, order)
        self.columnSortChanged.emit(
            self.model().headerData(logicalIndex, Qt.Orientation.Horizontal), order
        )

    def copy_current_cell(self) -> bool:
        """将当前单元格的显示文本复制到系统剪贴板。

        Returns:
            成功复制返回 ``True``，没有选中有效单元格或文本为空时返回 ``False``。
        """
        index = self.currentIndex()
        model = self.model()
        if not index.isValid() or model is None:
            return False
        value = model.data(index, Qt.ItemDataRole.DisplayRole)
        if value is None:
            return False
        QApplication.clipboard().setText(str(value))
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """拦截复制快捷键，将当前单元格文本写入剪贴板。

        Args:
            event: 键盘事件。
        """
        if event.matches(QKeySequence.StandardKey.Copy) and self.copy_current_cell():
            event.accept()
            return
        super().keyPressEvent(event)


class MVCTable(QWidget):
    error_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self._total_page: int = 1
        self._per_page_count: int = 10
        self._current_page: int = 1
        self._sort_column_value: Optional[Tuple[str, Qt.SortOrder]] = None

        self._view: MVCTableView = MVCTableView(parent=self)
        self._model: MVCTableModel = MVCTableModel()
        self._view.set_model(self._model)
        self._elide_delegate = ColumnElideDelegate(self._view)
        self._view.setItemDelegate(self._elide_delegate)

        self._main_layout = QVBoxLayout()
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(Theme.Spacing.S)
        self._main_layout.addWidget(self._view)
        self.setLayout(self._main_layout)

        # 信号连接
        self._view.columnSortChanged.connect(self._column_sort_changed)

    def get_view(self) -> MVCTableView:
        return self._view

    def get_model(self) -> MVCTableModel:
        return self._model

    def set_dataclass(self, dataclass: dataclass) -> None:
        """根据dataclass设置header"""
        header = [field.name for field in dataclass.__dataclass_fields__.values()]
        self._set_headers(header)

    def set_data(self, data: list[dataclass]) -> None:
        self.get_view().model().beginResetModel()
        self.get_model().set_data(data)
        self.get_view().model().endResetModel()

    def get_error_message_signal(self) -> Signal:
        return self.error_message

    def get_edit_rejected_signal(self) -> Signal:
        """获取单元格修改被拒绝信号。"""
        return self._model.edit_rejected

    def get_sort_column_value(self) -> Optional[Tuple[str, Qt.SortOrder]]:
        """获取上一次点击的排序的列名和排序方式, 如果没有则返回None"""
        return self._sort_column_value

    def reset_sort(self) -> None:
        """清除表格排序状态与表头排序指示器，不触发重新排序。"""
        self._sort_column_value = None
        header = self._view.horizontalHeader()
        previous_blocked = header.blockSignals(True)
        try:
            header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        finally:
            header.blockSignals(previous_blocked)

    def get_current_page_data(self) -> list[dataclass]:
        return self.get_model().get_data()

    def get_data(self) -> list[dataclass]:
        return self.get_model().get_data()

    def add_row(self, row: dataclass) -> None:
        self.get_view().model().beginResetModel()
        self.get_model().add_row(row)
        self.get_view().model().endResetModel()

    def clear(self) -> None:
        self._model.clear()

    def _column_sort_changed(self, column_name: str, order: Qt.SortOrder) -> None:
        self._sort_column_value = (column_name, order)

    def get_elide_delegate(self) -> ColumnElideDelegate:
        """获取表格项渲染委托。"""
        return self._elide_delegate

    def _set_headers(self, headers: List[str]) -> None:
        self._model.set_header(headers)
        self._view.set_header(headers)
        ean13_columns = {
            index
            for index, header in enumerate(headers)
            if "EAN13" in header or "Ean13" in header
        }
        self._elide_delegate.set_elide_left_columns(ean13_columns)

    def __getitem__(self, item):
        return self._model[item]

    def __setitem__(self, key, value):
        self._model[key] = value


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    @dataclass
    class TestData:
        name: str
        age: int
        birthday: date

    app = QApplication([])
    controller = MVCTable()
    controller.set_dataclass(TestData)
    controller.add_row(TestData("张三", 18, date(2000, 1, 1)))
    controller.add_row(TestData("李四", 20, date(1998, 1, 1)))
    controller.add_row(TestData("王五", 22, date(1996, 1, 1)))
    controller.add_row(TestData("赵六", 100, date(1994, 1, 1)))
    controller.add_row(TestData("赵7", 3000, date(1994, 1, 1)))
    controller.add_row(TestData("赵8", 2600, date(1994, 1, 1)))
    controller.show()
    app.exec()
