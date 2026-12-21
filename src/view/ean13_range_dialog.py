"""EAN13 连续区间展开核对弹窗。"""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets.components import (
    BodyLabel,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    PushButton,
    StrongBodyLabel,
)

from src.common.plugins.plugin_base import DataQueryOutcome, RangeSelection
from src.component.mvc_table_with_pagination import MVCTableWithPagination
from src.core.theme import Theme
from src.core.wms_dataclass import Ean13RangeItemDataclass


class Ean13RangeDialog(QDialog):
    """展示一个 EAN13 连续区间内的逐件库存明细，分页加载。"""

    def __init__(
        self,
        selection: RangeSelection,
        load_task_factory: Callable[
            [int, int, str], Callable[[], DataQueryOutcome]
        ],
        per_page_count: int,
        parent: QWidget | None = None,
    ) -> None:
        """创建区间明细弹窗。

        Args:
            selection: 区间定位信息（起始/结束 EAN13 与件数）。
            load_task_factory: 按 limit/offset/EAN13 过滤文本创建分页查询任务的工厂函数。
            per_page_count: 每页展示件数。
            parent: 父控件。
        """
        super().__init__(parent=parent)
        self._selection = selection
        self._load_task_factory = load_task_factory
        self._per_page_count = max(1, per_page_count)
        self.setWindowTitle("EAN13 区间明细")
        self.resize(920, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            Theme.Spacing.L,
            Theme.Spacing.L,
            Theme.Spacing.L,
            Theme.Spacing.L,
        )
        layout.setSpacing(Theme.Spacing.S)

        range_text = (
            f"{selection.start_ean13} ~ {selection.end_ean13}"
            if selection.count > 1
            else selection.start_ean13
        )
        self._context_label = StrongBodyLabel(
            f"{selection.title} · {range_text} · 共 {selection.count} 件", self
        )
        layout.addWidget(self._context_label)

        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(Theme.Spacing.S)
        self._filter_label = BodyLabel("EAN13 过滤:", self)
        self._filter_edit = LineEdit(self)
        self._filter_edit.setPlaceholderText(
            "输入 EAN13 过滤并查看商品（支持完整或部分号码）"
        )
        self._filter_edit.setClearButtonEnabled(True)
        filter_layout.addWidget(self._filter_label)
        filter_layout.addWidget(self._filter_edit, 1)
        layout.addLayout(filter_layout)

        self._table = MVCTableWithPagination(self)
        self._table.set_dataclass(Ean13RangeItemDataclass)
        layout.addWidget(self._table)

        footer = QHBoxLayout()
        footer.setSpacing(Theme.Spacing.S)
        self._page_info_label = BodyLabel("共 0 件，第 1/1 页", self)
        footer.addWidget(self._page_info_label)
        footer.addStretch(1)
        self._close_button = PushButton("关闭", self)
        footer.addWidget(self._close_button)
        layout.addLayout(footer)

        self._close_button.clicked.connect(self.accept)
        self._filter_edit.textChanged.connect(self._on_filter_changed)
        self._table.get_pagination_current_page_signal().connect(
            self._load_page
        )
        self._table.get_pagination_error_message_signal().connect(
            self._on_pagination_error
        )
        self._load_page(1)

    def get_table(self) -> MVCTableWithPagination:
        """获取弹窗中的明细表格。"""
        return self._table

    def get_context_label(self) -> StrongBodyLabel:
        """获取区间上下文说明标签。"""
        return self._context_label

    def get_filter_edit(self) -> LineEdit:
        """获取 EAN13 过滤输入框。"""
        return self._filter_edit

    def get_page_info_label(self) -> BodyLabel:
        """获取分页信息标签。"""
        return self._page_info_label

    def _on_filter_changed(self, _text: str) -> None:
        """过滤文本变化时回到第一页重新加载。"""
        self._table.reset_current_page()
        self._load_page(1)

    def _load_page(self, page: int) -> None:
        """加载指定页的逐件明细。"""
        limit = self._per_page_count
        offset = (max(1, page) - 1) * limit
        filter_text = self._filter_edit.text().strip()
        task = self._load_task_factory(limit, offset, filter_text)
        outcome = task()
        total_pages = max(1, outcome.total_pages)
        self._table.set_total_pages(total_pages)
        self._table.set_data(list(outcome.rows))
        current_page = min(max(1, page), total_pages)
        self._page_info_label.setText(
            f"共 {outcome.total_count} 件，第 {current_page}/{total_pages} 页"
        )

    def _on_pagination_error(self, message: str) -> None:
        """分页输入非法时显示警告。"""
        w = InfoBar.warning(
            title="页码输入错误",
            content=message,
            orient=Qt.Orientation.Vertical,
            isClosable=False,
            position=InfoBarPosition.TOP_RIGHT,
            duration=4000,
            parent=self,
        )
        w.show()
