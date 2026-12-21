import math
from collections.abc import Callable
from datetime import date, datetime
from typing import Optional

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import ToolTipFilter
from qfluentwidgets.components import BodyLabel, CalendarPicker, PushButton

from src.common.database.controller.database_plugin_controller import (
    DatabasePluginController,
)
from src.common.plugins.plugin_base import (
    DataQueryOutcome,
    HierarchicalDatabasePlugin,
    RangeSelection,
)
from src.config import cfg
from src.core.theme import Theme
from src.core.wms_dataclass import (
    DataclassBase,
    ReturnTimesDetailDataclass,
    ReturnTimesSummaryDataclass,
)


class CustomWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.main_layout = QVBoxLayout()
        self.main_layout.setSpacing(Theme.Spacing.S)

        # 设置起始时间
        self.start_layout = QHBoxLayout()
        self.start_layout.setSpacing(Theme.Spacing.S)
        self.start_lb = BodyLabel()
        self.start_lb.setText("设置起始时间:")
        self.start_calendar_picker = CalendarPicker()
        self.start_calendar_picker.setText("起始时间")
        self.start_calendar_picker.setDateFormat("yyyy-MM-dd")
        self.start_setting_btn = PushButton()
        self.start_setting_btn.setText("将起始时间设为2000年1月1日")
        self.start_setting_btn.setToolTip("使用这样的方式可以查看所有的退货率")

        self.start_layout.addWidget(self.start_lb)
        self.start_layout.addWidget(self.start_calendar_picker)
        self.start_layout.addWidget(self.start_setting_btn)
        self.main_layout.addLayout(self.start_layout)

        # 设置结束时间
        self.end_layout = QHBoxLayout()
        self.end_layout.setSpacing(Theme.Spacing.S)
        self.end_lb = BodyLabel()
        self.end_lb.setText("设置结束时间:")
        self.end_calendar_picker = CalendarPicker()
        self.end_calendar_picker.setText("结束时间")
        self.end_calendar_picker.setDateFormat("yyyy-MM-dd")
        self.end_calendar_btn = PushButton()
        self.end_calendar_btn.setText("将所有时间设为今天")
        self.end_calendar_btn.setToolTip("使用这样的方式可以查看到今天的退货率")

        self.end_layout.addWidget(self.end_lb)
        self.end_layout.addWidget(self.end_calendar_picker)
        self.end_layout.addWidget(self.end_calendar_btn)
        self.main_layout.addLayout(self.end_layout)

        self.setLayout(self.main_layout)

        self.start_setting_btn.clicked.connect(self.set_start_time_from_2000)
        self.end_calendar_btn.clicked.connect(self.set_end_time_today)

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))

    def set_start_time_from_2000(self):
        self.start_calendar_picker.setDate(QDate(2000, 1, 1))

    def set_end_time_today(self):
        today = datetime.today()
        self.end_calendar_picker.setDate(QDate(today.year, today.month, today.day))
        self.start_calendar_picker.setDate(QDate(today.year, today.month, today.day))


class ReturnTimesPlugin(HierarchicalDatabasePlugin):
    plugin_name: str = "查看退货"
    has_custom_widget: bool = True
    has_initialize: bool = True
    level1_table_dataclass = ReturnTimesSummaryDataclass
    level2_table_dataclass = ReturnTimesDetailDataclass
    # 用于控制分页
    total_pages: int = 1
    current_page: int = 1
    per_page_count: int = cfg.get(cfg.max_table_rows)

    def get_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[DataclassBase]:
        start_date, end_date = self._capture_date_range()
        return self._query_data(
            start_date,
            end_date,
            self.current_level,
            self.selected_brand,
            self.selected_item_name,
            limit=limit,
            offset=offset,
        )

    def create_query_task(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> Callable[[], DataQueryOutcome]:
        """在主线程读取日期区间与层级后生成后台查询任务。"""
        start_date, end_date = self._capture_date_range()
        level = self.current_level
        brand = self.selected_brand
        item_name = self.selected_item_name

        def run() -> DataQueryOutcome:
            rows = self._query_data(
                start_date,
                end_date,
                level,
                brand,
                item_name,
                limit=limit,
                offset=offset,
            )
            return DataQueryOutcome(
                rows=rows,
                total_pages=self.total_pages,
                total_count=self.total_count,
            )

        return run

    def _capture_date_range(self) -> tuple[date | None, date | None]:
        """在主线程采集起止日期，任意一端无效时返回空区间表示不过滤。"""
        start_time = self._custom_widget.start_calendar_picker.getDate()
        end_time = self._custom_widget.end_calendar_picker.getDate()
        if not start_time.isValid() or not end_time.isValid():
            return None, None
        start_date = self._custom_widget.start_calendar_picker.date.toPython()
        end_date = self._custom_widget.end_calendar_picker.date.toPython()
        if start_date >= end_date:
            start_date, end_date = end_date, start_date
        return start_date, end_date

    def _query_data(
        self,
        start_date: date | None,
        end_date: date | None,
        level: int,
        brand: Optional[str],
        item_name: Optional[str],
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> list[DataclassBase]:
        """按当前层级查询退货汇总或 EAN13 连续区间。"""
        if level == 2:
            if brand is None or item_name is None:
                self.total_count = 0
                self.total_pages = 1
                return []
            rows, total_count = self._database_plugin_controller.get_return_ranges(
                brand,
                item_name,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                offset=offset,
            )
        else:
            rows, total_count = (
                self._database_plugin_controller.get_return_summary_groups(
                    start_date=start_date,
                    end_date=end_date,
                    limit=limit,
                    offset=offset,
                )
            )
        self.total_count = total_count
        self.total_pages = max(1, math.ceil(total_count / self.per_page_count))
        return list(rows)

    def get_range_selection(self, row: DataclassBase) -> Optional[RangeSelection]:
        if not isinstance(row, ReturnTimesDetailDataclass):
            return None
        return self._make_range_selection(
            row.起始EAN13,
            row.结束EAN13,
            row.件数,
            f"{self.get_breadcrumb_text()} · 批次 {row.批次编号}",
        )

    def get_description(self) -> str:
        return (
            "查看退货情况, 可以通过点击表头进行排序\n"
            "先按品牌与产品名称汇总,点击后查看批次详情与 EAN13 区间\n"
            "默认情况下直接点击开始查找按钮即可查看所有的退货情况"
        )

    def get_custom_widget(self) -> QWidget:
        self._custom_widget = CustomWidget()
        self.custom_widget = self._custom_widget
        return self._custom_widget

    def _initialize(self) -> None:
        self._custom_widget = CustomWidget()
        self.custom_widget = self._custom_widget
        self._database_plugin_controller = DatabasePluginController()

    def _connect_signals(self) -> None:
        pass


if __name__ == "__main__":
    app = QApplication([])
    widget = CustomWidget()
    widget.show()
    app.exec()
