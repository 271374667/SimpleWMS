"""表格通用行为配置。

集中提供项目内所有表格共享的界面行为，避免各视图重复编写设置代码。
"""

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QHeaderView, QTableView


class TableBehavior:
    """表格通用行为配置门面。

    Attributes:
        MIN_SECTION_WIDTH: 每列允许的最小宽度（像素）。所有列在视窗内必须保留该宽度，
            既防止把列拖拽到不可见，也防止放大某列时把其他列挤出视窗。
    """

    MIN_SECTION_WIDTH: int = 72

    @staticmethod
    def enable_header_free_resize(table: QTableView) -> None:
        """开启表头自由拉伸，并保证所有列始终在视窗内可见。

        所有列初始平均分配可用宽度；用户拖拽任意列时，相邻列按需伸缩以保持总宽度等于
        视窗宽度，每列都不会低于 ``MIN_SECTION_WIDTH``，也不会因放大某列而让其他列被挤出
        视窗（全部列达到最小宽度后，被拖拽列的宽度会被限制在上限）；窗口尺寸变化时重新
        适配当前宽度。

        Args:
            table: 任意 ``QTableView`` 或 ``QTableWidget`` 实例。
        """
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(TableBehavior.MIN_SECTION_WIDTH)
        # 关闭 QHeaderView 自带的末列拉伸，改由 _TableHeaderBalancer 统一分配全部列宽，
        # 否则拖拽放大列时末列会被自动压缩/回弹导致其他列被挤出视窗。
        header.setStretchLastSection(False)
        _TableHeaderBalancer(table)


class _TableHeaderBalancer(QObject):
    """表头列宽约束器：平均分配初始列宽，并约束拖拽/缩放后所有列保持可见。

    Note:
        以表格对象作为父对象，随表格一起销毁，无需调用方持有引用。
        关闭 ``stretchLastSection`` 后由本类统一计算并应用全部列宽：初始平均分配、
        拖拽时相邻列伸缩保持总宽度不变、窗口变化时重新适配，末列同样受最小宽度约束。
    """

    def __init__(self, table: QTableView) -> None:
        super().__init__(table)
        self._table = table
        self._header = table.horizontalHeader()
        self._is_adjusting: bool = False
        self._user_resized: bool = False
        self._widths: list[int] = []
        self._balance_timer = QTimer(self)
        self._balance_timer.setSingleShot(True)
        self._balance_timer.setInterval(0)
        self._balance_timer.timeout.connect(self._balance_if_possible)
        table.viewport().installEventFilter(self)
        self._header.sectionResized.connect(self._on_section_resized)
        self._header.sectionCountChanged.connect(self._on_section_count_changed)
        self._schedule_balance()

    def _on_section_resized(
        self, logical_index: int, old_size: int, new_size: int
    ) -> None:
        """处理用户拖拽列宽：约束该列上限并让其他列按序伸缩，保证总和不变。

        Args:
            logical_index: 被调整的列索引。
            old_size: 调整前的列宽。
            new_size: 调整后的列宽。
        """
        if self._is_adjusting:
            return
        count = self._header.count()
        if count <= 1 or not 0 <= logical_index < count:
            return
        self._user_resized = True
        total_width = self._header.width()
        min_width = TableBehavior.MIN_SECTION_WIDTH
        if total_width <= 0:
            return
        if total_width < count * min_width:
            # 视窗连所有列的最小宽度都放不下：只保底单列最小宽度，允许横向滚动
            self._apply_widths([min_width] * count)
            return
        if len(self._widths) != count:
            self._widths = self._fit_widths_to_total(
                [self._header.sectionSize(i) for i in range(count)],
                total_width,
            )
        widths = list(self._widths)
        max_width = total_width - (count - 1) * min_width
        desired = max(min_width, min(new_size, max_width))
        delta = desired - widths[logical_index]
        widths[logical_index] = desired
        if delta > 0:
            # 放大某列：先压缩右侧相邻列（从近到远），不够再压缩左侧列，全部不低于最小值
            remaining = delta
            order = list(range(logical_index + 1, count)) + list(
                range(logical_index - 1, -1, -1)
            )
            for column in order:
                if remaining <= 0:
                    break
                slack = widths[column] - min_width
                if slack <= 0:
                    continue
                take = min(slack, remaining)
                widths[column] -= take
                remaining -= take
            if remaining > 0:
                widths[logical_index] -= remaining
        elif delta < 0:
            # 缩小某列：释放的空间交给相邻列（优先右侧，末列交给左侧），维持总宽度不变
            neighbor = (
                logical_index + 1
                if logical_index + 1 < count
                else max(0, logical_index - 1)
            )
            widths[neighbor] += -delta
        self._apply_widths(widths)

    def _on_section_count_changed(self, old_count: int, new_count: int) -> None:
        """列数变化时重置状态并重新平均分配。"""
        self._user_resized = False
        self._widths = []
        self._schedule_balance()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """在视口首次显示或尺寸变化时重新适配列宽。"""
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._schedule_balance()
        return False

    def _schedule_balance(self) -> None:
        """延迟到布局完成后再适配列宽，避免使用过期的表头宽度。"""
        self._balance_timer.start()

    def _balance_if_possible(self) -> None:
        """在表头宽度有效时计算并应用列宽。"""
        if self._is_adjusting:
            return
        count = self._header.count()
        total_width = self._header.width()
        if count <= 0 or total_width <= 0:
            return
        min_width = TableBehavior.MIN_SECTION_WIDTH
        if not self._user_resized or len(self._widths) != count:
            if total_width <= count * min_width:
                widths = [min_width] * count
            else:
                base_width, remainder = divmod(total_width, count)
                widths = [
                    max(min_width, base_width + (1 if column < remainder else 0))
                    for column in range(count)
                ]
        else:
            widths = self._fit_widths_to_total(self._widths, total_width)
        self._apply_widths(widths)

    def _fit_widths_to_total(self, widths: list[int], total_width: int) -> list[int]:
        """把一组列宽适配到指定总宽度，所有列保持最小宽度。

        Args:
            widths: 期望列宽列表。
            total_width: 表头可用总宽度。

        Returns:
            调整后的列宽列表，总和不超过/等于 ``total_width``（可达时严格相等）。
        """
        count = len(widths)
        min_width = TableBehavior.MIN_SECTION_WIDTH
        if count == 0:
            return []
        if total_width <= count * min_width:
            return [min_width] * count
        result = [max(min_width, width) for width in widths]
        diff = total_width - sum(result)
        if diff > 0:
            # 有多余空间时全部给末列，保留用户/既有列宽
            result[-1] += diff
        elif diff < 0:
            # 空间不足时从右往左压缩到最小宽度，保证所有列仍在视窗内
            need = -diff
            for column in range(count - 1, -1, -1):
                if need <= 0:
                    break
                slack = result[column] - min_width
                if slack <= 0:
                    continue
                take = min(slack, need)
                result[column] -= take
                need -= take
        return result

    def _apply_widths(self, widths: list[int]) -> None:
        """统一应用目标列宽。

        Args:
            widths: 目标列宽列表。
        """
        self._is_adjusting = True
        try:
            self._widths = list(widths)
            for column, width in enumerate(widths):
                if self._header.sectionSize(column) != width:
                    self._header.resizeSection(column, width)
        finally:
            self._is_adjusting = False
