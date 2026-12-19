"""表格通用行为配置。

集中提供项目内所有表格共享的界面行为，避免各视图重复编写设置代码。
"""

from PySide6.QtWidgets import QHeaderView, QTableView


class TableBehavior:
    """表格通用行为配置门面。"""

    @staticmethod
    def enable_header_free_resize(table: QTableView) -> None:
        """开启表头自由拉伸，允许用户拖拽列边界调整列宽。

        Args:
            table: 任意 ``QTableView`` 或 ``QTableWidget`` 实例。
        """
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
