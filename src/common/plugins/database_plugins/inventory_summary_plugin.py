import math
from collections.abc import Callable
from typing import Optional

from PySide6.QtWidgets import QWidget

from src.common.database.controller.database_plugin_controller import (
    DatabasePluginController,
)
from src.common.plugins.plugin_base import (
    DataQueryOutcome,
    HierarchicalDatabasePlugin,
    RangeSelection,
)
from src.config import cfg
from src.core.wms_dataclass import (
    DataclassBase,
    InventoryBatchSummaryDataclass,
    InventorySummaryDataclass,
    InventoryWaveSummaryDataclass,
)
from src.view.component_view.inventory_summary_plugin_component_view import (
    InventorySummaryPluginComponentView,
)


class InventorySummaryPlugin(HierarchicalDatabasePlugin):
    """库存汇总插件：按品牌与产品名称汇总，再下钻到批次/波次与 EAN13 区间。"""

    plugin_name: str = "库存汇总"
    has_custom_widget: bool = True
    has_initialize: bool = True
    level1_table_dataclass = InventorySummaryDataclass
    level2_table_dataclass = InventoryBatchSummaryDataclass
    total_pages: int = 1
    current_page: int = 1
    per_page_count: int = cfg.get(cfg.max_table_rows)

    def get_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[DataclassBase]:
        """按当前层级查询库存汇总数据。"""
        level = self.current_level
        brand = self.selected_brand
        item_name = self.selected_item_name
        wave_mode = self.custom_widget.is_wave_mode()
        return self._query_data(level, brand, item_name, wave_mode, limit, offset)

    def create_query_task(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> Callable[[], DataQueryOutcome]:
        """在主线程采集层级、分组与归类方式后生成后台查询任务。"""
        level = self.current_level
        brand = self.selected_brand
        item_name = self.selected_item_name
        wave_mode = self.custom_widget.is_wave_mode()

        def run() -> DataQueryOutcome:
            rows = self._query_data(
                level, brand, item_name, wave_mode, limit, offset
            )
            return DataQueryOutcome(
                rows=rows,
                total_pages=self.total_pages,
                total_count=self.total_count,
            )

        return run

    def _query_data(
        self,
        level: int,
        brand: Optional[str],
        item_name: Optional[str],
        wave_mode: bool,
        limit: Optional[int],
        offset: Optional[int],
    ) -> list[DataclassBase]:
        """根据层级与分组查询数据并更新总数/页数。"""
        if level == 2:
            if brand is None or item_name is None:
                self.total_count = 0
                self.total_pages = 1
                return []
            if wave_mode:
                rows, total_count = (
                    self._database_plugin_controller.get_inventory_wave_ranges(
                        brand, item_name, limit=limit, offset=offset
                    )
                )
            else:
                rows, total_count = (
                    self._database_plugin_controller.get_inventory_batch_ranges(
                        brand, item_name, limit=limit, offset=offset
                    )
                )
        else:
            rows, total_count = (
                self._database_plugin_controller.get_inventory_summary_groups(
                    limit=limit, offset=offset
                )
            )
        self.total_count = total_count
        self.total_pages = max(1, math.ceil(total_count / self.per_page_count))
        return list(rows)

    def get_level2_table_dataclass(self) -> type[DataclassBase]:
        if self.custom_widget.is_wave_mode():
            return InventoryWaveSummaryDataclass
        return InventoryBatchSummaryDataclass

    def get_range_selection(self, row: DataclassBase) -> Optional[RangeSelection]:
        if isinstance(row, InventoryBatchSummaryDataclass):
            return self._make_range_selection(
                row.起始EAN13,
                row.结束EAN13,
                row.件数,
                f"{self.get_breadcrumb_text()} · 批次 {row.批次编号}",
            )
        if isinstance(row, InventoryWaveSummaryDataclass):
            return self._make_range_selection(
                row.起始EAN13,
                row.结束EAN13,
                row.件数,
                f"{self.get_breadcrumb_text()} · 波次 {row.波次编号}",
            )
        return None

    def get_description(self) -> str:
        return (
            "库存汇总,先按品牌与产品名称汇总库存数量\n"
            "点击汇总行后按批次或波次查看连续的 EAN13 区间"
        )

    def _create_custom_widget(self) -> InventorySummaryPluginComponentView:
        widget = InventorySummaryPluginComponentView()
        widget.query_changed.connect(self._notify_query_action)
        return widget

    def get_custom_widget(self) -> QWidget:
        self.custom_widget = self._create_custom_widget()
        return self.custom_widget

    def _initialize(self) -> None:
        self.custom_widget = self._create_custom_widget()
        self._database_plugin_controller = DatabasePluginController()

    def _connect_signals(self) -> None: ...
