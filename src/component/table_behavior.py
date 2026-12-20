"""表格通用行为配置。

集中提供项目内所有表格共享的界面行为，避免各视图重复编写设置代码。
"""

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QHeaderView, QTableView


class TableBehavior:
    """表格通用行为配置门面。

    Attributes:
        MIN_SECTION_WIDTH: 每列允许的最小宽度（像素），防止用户拖拽把列宽压到不可见后无法找回。
    """

    MIN_SECTION_WIDTH: int = 72

    @staticmethod
    def enable_header_free_resize(table: QTableView) -> None:
        """开启表头自由拉伸，并让末列默认占满剩余宽度。

        所有列初始平均分配可用宽度；用户拖拽任意列后保留自定义列宽，
        末列继续自动填充右侧空白区域；任何列都不会被压缩到最小宽度以下。

        Args:
            table: 任意 ``QTableView`` 或 ``QTableWidget`` 实例。
        """
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(TableBehavior.MIN_SECTION_WIDTH)
        header.setStretchLastSection(True)
        _TableHeaderBalancer(table)


class _TableHeaderBalancer(QObject):
    """表头列宽均衡器：首次显示或列数变化时平均分配列宽。

    Note:
        以表格对象作为父对象，随表格一起销毁，无需调用方持有引用。
    """

    def __init__(self, table: QTableView) -> None:
        super().__init__(table)
        self._table = table
        self._header = table.horizontalHeader()
        self._is_balancing: bool = False
        self._user_resized: bool = False
        self._balance_timer = QTimer(self)
        self._balance_timer.setSingleShot(True)
        self._balance_timer.setInterval(0)
        self._balance_timer.timeout.connect(self._balance_if_possible)
        table.viewport().installEventFilter(self)
        self._header.sectionResized.connect(self._on_section_resized)
        self._header.sectionCountChanged.connect(self._on_section_count_changed)

    def _on_section_resized(
        self, logical_index: int, old_size: int, new_size: int
    ) -> None:
        """记录用户手动调整列宽，之后不再自动平均分配。"""
        if self._is_balancing:
            return
        # 末列由自动填充触发的尺寸变化不算用户操作
        if logical_index != self._header.count() - 1:
            self._user_resized = True

    def _on_section_count_changed(self, old_count: int, new_count: int) -> None:
        """列数变化时重置状态并重新平均分配。"""
        self._user_resized = False
        self._schedule_balance()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """在视口首次显示或尺寸变化时平均分配列宽。"""
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._schedule_balance()
        return False

    def _schedule_balance(self) -> None:
        """延迟到布局完成后再平均分配，避免使用过期的表头宽度。"""
        if not self._user_resized:
            self._balance_timer.start()

    def _balance_if_possible(self) -> None:
        """在未发生用户拖拽且表格可用宽度有效时平均分配列宽。"""
        if self._user_resized or self._is_balancing:
            return
        count = self._header.count()
        total_width = self._header.width()
        if count <= 0 or total_width <= 0:
            return
        base_width, remainder = divmod(total_width, count)
        self._is_balancing = True
        try:
            for column in range(count):
                width = max(
                    TableBehavior.MIN_SECTION_WIDTH,
                    base_width + (1 if column < remainder else 0),
                )
                self._header.resizeSection(column, width)
        finally:
            self._is_balancing = False
