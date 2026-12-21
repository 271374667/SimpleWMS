"""按列控制文本省略方向的表格委托。"""

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QStyleOptionViewItem, QTableView
from qfluentwidgets.components.widgets.table_view import TableItemDelegate


class ColumnElideDelegate(TableItemDelegate):
    """允许指定列从左侧省略文本的表格条目委托。"""

    def __init__(self, parent: QTableView | None = None) -> None:
        super().__init__(parent)
        self._elide_left_columns: set[int] = set()

    def set_elide_left_columns(self, columns: set[int]) -> None:
        """设置需要从左侧省略文本的列索引集合。"""
        self._elide_left_columns = set(columns)

    def get_elide_left_columns(self) -> set[int]:
        """获取当前配置为从左侧省略的列索引集合。"""
        return set(self._elide_left_columns)

    def initStyleOption(
        self, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        """为 EAN13 等需要保留尾部信息的列设置左侧省略。"""
        super().initStyleOption(option, index)
        if index.column() in self._elide_left_columns:
            option.textElideMode = Qt.TextElideMode.ElideLeft
