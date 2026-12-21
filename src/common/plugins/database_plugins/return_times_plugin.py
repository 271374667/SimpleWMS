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
from src.common.plugins.plugin_base import DataQueryOutcome, DatabasePluginBase
from src.config import cfg
from src.core.theme import Theme
from src.core.wms_dataclass import ReturnTimesDataclass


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


class ReturnTimesPlugin(DatabasePluginBase):
    plugin_name: str = "查看退货"
    has_custom_widget: bool = True
    has_initialize: bool = True
    table_dataclass = ReturnTimesDataclass
    # 用于控制分页
    total_pages: int = 1
    current_page: int = 1
    per_page_count: int = cfg.get(cfg.max_table_rows)

    def get_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[ReturnTimesDataclass]:
        start_date, end_date = self._capture_date_range()
        return self._query_data(start_date, end_date, limit=limit, offset=offset)

    def create_query_task(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> Callable[[], DataQueryOutcome]:
        """在主线程读取日期区间后生成后台查询任务。"""
        start_date, end_date = self._capture_date_range()

        def run() -> DataQueryOutcome:
            rows = self._query_data(start_date, end_date, limit=limit, offset=offset)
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
        return (
            self._custom_widget.start_calendar_picker.date.toPython(),
            self._custom_widget.end_calendar_picker.date.toPython(),
        )

    def _query_data(
        self,
        start_date: date | None,
        end_date: date | None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> list[ReturnTimesDataclass]:
        """按采集到的日期区间执行数据库查询、过滤与分页。"""
        data = self._database_plugin_controller.get_return_data()
        if start_date is not None and end_date is not None:
            if start_date >= end_date:
                start_date, end_date = end_date, start_date
            result = [i for i in data if start_date <= i.入库时间.date() <= end_date]
        else:
            result = list(data)
        self.total_count = len(result)
        self.total_pages = max(1, math.ceil(self.total_count / self.per_page_count))
        if offset:
            result = result[offset:]
        if limit is not None:
            result = result[:limit]
        return result

    def get_description(self) -> str:
        return (
            "查看退货情况, 可以通过点击表头进行排序\n"
            "默认情况下直接点击开始查找按钮即可查看所有的退货情况"
        )

    def get_custom_widget(self) -> QWidget:
        self._custom_widget = CustomWidget()
        return self._custom_widget

    def _initialize(self) -> None:
        self._custom_widget = CustomWidget()
        self._database_plugin_controller = DatabasePluginController()

    def _connect_signals(self) -> None:
        pass


if __name__ == "__main__":
    app = QApplication([])
    widget = CustomWidget()
    widget.show()
    app.exec()
