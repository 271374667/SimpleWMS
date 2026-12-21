import math
from collections.abc import Callable
from typing import Optional

from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, SpinBox, ToolTipFilter

from src.common.database.controller.database_plugin_controller import (
    DatabasePluginController,
)
from src.common.database.utils import convert
from src.common.plugins.plugin_base import (
    DataQueryOutcome,
    HierarchicalDatabasePlugin,
    RangeSelection,
)
from src.config import cfg
from src.core.theme import Theme
from src.core.wms_dataclass import (
    DataclassBase,
    UnsalableDataclass,
    UnsalableDetailDataclass,
    UnsalableSummaryDataclass,
)


class UnsalableWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.main_layout = QVBoxLayout()
        self.main_layout.setSpacing(Theme.Spacing.S)

        # 设置第一阶段
        self.first_stage_group = QGroupBox("第一阶段")
        self.first_stage_layout = QHBoxLayout()
        self.first_stage_layout.setSpacing(Theme.Spacing.S)
        self.first_stage_day_label = BodyLabel()
        self.first_stage_day_spin_box = SpinBox()
        self.first_state_value_label = BodyLabel()
        self.first_state_value_spin_box = SpinBox()

        # 设置第一阶段的文本框和标签
        self.first_stage_day_label.setText("轻微滞销天数:")
        self.first_stage_day_spin_box.setValue(3)
        self.first_stage_day_spin_box.setRange(0, 100)
        self.first_stage_day_spin_box.setSuffix("天")
        self.first_stage_day_spin_box.setSingleStep(1)
        self.first_stage_day_spin_box.setToolTip(
            "当商品存放时间在当前时间和中度滞销时间期间且满足轻微滞销的百分比,商品会被标记为滞销"
        )
        self.first_stage_day_label.setBuddy(self.first_stage_day_spin_box)
        self.first_stage_layout.addWidget(self.first_stage_day_label)
        self.first_stage_layout.addWidget(self.first_stage_day_spin_box)

        self.first_state_value_label.setText("轻微滞销百分比:")
        self.first_state_value_spin_box.setValue(80)
        self.first_state_value_spin_box.setRange(0, 100)
        self.first_state_value_spin_box.setSuffix("%")
        self.first_state_value_spin_box.setSingleStep(1)
        self.first_state_value_spin_box.setToolTip(
            "轻微滞销天数和中度滞销天数期间达到百分比数量的商品,会被标记为轻微滞销"
        )
        self.first_state_value_label.setBuddy(self.first_state_value_spin_box)
        self.first_stage_layout.addWidget(self.first_state_value_label)
        self.first_stage_layout.addWidget(self.first_state_value_spin_box)

        self.first_stage_group.setLayout(self.first_stage_layout)
        self.main_layout.addWidget(self.first_stage_group)

        # 设置第二阶段
        self.second_stage_group = QGroupBox("第二阶段")
        self.second_stage_layout = QHBoxLayout()
        self.second_stage_layout.setSpacing(Theme.Spacing.S)
        self.second_stage_day_label = BodyLabel()
        self.second_stage_day_spin_box = SpinBox()
        self.second_state_value_label = BodyLabel()
        self.second_state_value_spin_box = SpinBox()

        # 设置第二阶段的文本框和标签
        self.second_stage_day_label.setText("中等滞销天数:")
        self.second_stage_day_spin_box.setValue(7)
        self.second_stage_day_spin_box.setRange(1, 100)
        self.second_stage_day_spin_box.setSuffix("天")
        self.second_stage_day_spin_box.setSingleStep(1)
        self.second_stage_day_spin_box.setToolTip(
            "设置中等滞销的天数,该天数必须大于轻微滞销的天数,且小于严重滞销的天数"
        )
        self.second_stage_day_label.setBuddy(self.second_stage_day_spin_box)
        self.second_stage_layout.addWidget(self.second_stage_day_label)
        self.second_stage_layout.addWidget(self.second_stage_day_spin_box)

        self.second_state_value_label.setText("中等滞销百分比:")
        self.second_state_value_spin_box.setValue(70)
        self.second_state_value_spin_box.setRange(0, 100)
        self.second_state_value_spin_box.setSuffix("%")
        self.second_state_value_spin_box.setSingleStep(1)
        self.second_state_value_spin_box.setToolTip(
            "在中等滞销天数和严重滞销期间达到此百分比数量的商品,会被标记为中等滞销"
        )
        self.second_state_value_label.setBuddy(self.second_state_value_spin_box)
        self.second_stage_layout.addWidget(self.second_state_value_label)
        self.second_stage_layout.addWidget(self.second_state_value_spin_box)

        self.second_stage_group.setLayout(self.second_stage_layout)
        self.main_layout.addWidget(self.second_stage_group)

        # 设置第三阶段
        self.third_stage_group = QGroupBox("第三阶段")
        self.third_stage_layout = QHBoxLayout()
        self.third_stage_layout.setSpacing(Theme.Spacing.S)
        self.third_stage_day_label = BodyLabel()
        self.third_stage_day_spin_box = SpinBox()

        # 设置第三阶段的文本框和标签
        self.third_stage_day_label.setText("严重滞销天数:")
        self.third_stage_day_spin_box.setValue(30)
        self.third_stage_day_spin_box.setRange(1, 100)
        self.third_stage_day_spin_box.setSuffix("天")
        self.third_stage_day_spin_box.setSingleStep(1)
        self.third_stage_day_spin_box.setToolTip(
            "设置严重滞销的天数,大于这个天数的商品都会被标记为严重滞销"
        )
        self.third_stage_day_label.setBuddy(self.third_stage_day_spin_box)
        self.third_stage_layout.addWidget(self.third_stage_day_label)
        self.third_stage_layout.addWidget(self.third_stage_day_spin_box)

        self.third_stage_group.setLayout(self.third_stage_layout)
        self.main_layout.addWidget(self.third_stage_group)

        # 设置一些规则
        self.first_state_value_spin_box.valueChanged.connect(self._validate_rule)
        self.second_state_value_spin_box.valueChanged.connect(self._validate_rule)
        self.first_stage_day_spin_box.valueChanged.connect(self._validate_rule)
        self.second_stage_day_spin_box.valueChanged.connect(self._validate_rule)
        self.third_stage_day_spin_box.valueChanged.connect(self._validate_rule)

        self.setLayout(self.main_layout)

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))

    def _validate_rule(self):
        # 首先是两个天数,中等滞销的天数必须大于轻微滞销的天数,严重滞销的天数必须大于中等滞销的天数
        if (
            self.first_stage_day_spin_box.value()
            >= self.second_stage_day_spin_box.value()
        ):
            self.second_stage_day_spin_box.setValue(
                self.first_stage_day_spin_box.value() + 1
            )
        if (
            self.second_stage_day_spin_box.value()
            >= self.third_stage_day_spin_box.value()
        ):
            self.third_stage_day_spin_box.setValue(
                self.second_stage_day_spin_box.value() + 1
            )
        # 然后是严重滞销的百分比必须小于中等滞销的百分比,中等滞销的百分比必须小于轻微滞销的百分比
        if (
            self.first_state_value_spin_box.value()
            <= self.second_state_value_spin_box.value()
        ):
            self.second_state_value_spin_box.setValue(
                self.first_state_value_spin_box.value() - 1
            )


class UnsalablePlugin(HierarchicalDatabasePlugin):
    """滞销售商品插件，按品牌/产品名称汇总并下钻到批次与 EAN13 区间。

    滞销分为3个阶段，第一个阶段如果大于等于3天内小于7条库存量大于50%，那么就会被标记为轻微滞销
    第二个阶段如果大于7天，库存量还剩70%的商品，那么就会被标记为中等滞销
    第三个阶段如果30天内没有卖出的商品，全部会被标记为严重滞销

    上面的这些数据都需要可以直接在界面上设置
    """

    plugin_name: str = "滞销商品"
    level1_table_dataclass = UnsalableSummaryDataclass
    level2_table_dataclass = UnsalableDetailDataclass
    has_custom_widget: bool = True
    has_initialize: bool = True
    # 用于控制分页
    total_pages: int = 1
    current_page: int = 1
    per_page_count: int = cfg.get(cfg.max_table_rows)

    def get_data(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[DataclassBase]:
        settings = self._capture_thresholds()
        return self._query_data(
            settings,
            self.current_level,
            self.selected_brand,
            self.selected_item_name,
            limit=limit,
            offset=offset,
        )

    def create_query_task(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> Callable[[], DataQueryOutcome]:
        """在主线程读取阈值和层级后生成后台查询任务。"""
        settings = self._capture_thresholds()
        level = self.current_level
        brand = self.selected_brand
        item_name = self.selected_item_name

        def run() -> DataQueryOutcome:
            rows = self._query_data(
                settings, level, brand, item_name, limit=limit, offset=offset
            )
            return DataQueryOutcome(
                rows=rows,
                total_pages=self.total_pages,
                total_count=self.total_count,
            )

        return run

    def _capture_thresholds(self) -> tuple[int, int, int, int, int]:
        """采集滞销四个阶段阈值与严重滞销天数。"""
        return (
            self._custom_widget.first_stage_day_spin_box.value(),
            self._custom_widget.first_state_value_spin_box.value(),
            self._custom_widget.second_stage_day_spin_box.value(),
            self._custom_widget.second_state_value_spin_box.value(),
            self._custom_widget.third_stage_day_spin_box.value(),
        )

    @staticmethod
    def _matches_threshold(
        each: UnsalableDataclass,
        settings: tuple[int, int, int, int, int],
    ) -> bool:
        """按原有滞销阈值规则判断单个分组是否命中。"""
        level_1_day, level_1_value, level_2_day, level_2_value, level_3_day = settings
        level_1_condition = (
            (each.入库天数 >= level_1_day)
            and (each.入库天数 < level_2_day)
            and (each.存货率 >= level_1_value)
        )
        level_2_condition = (each.入库天数 >= level_2_day) and (
            each.存货率 >= level_2_value
        )
        level_3_condition = each.入库天数 >= level_3_day
        return level_1_condition or level_2_condition or level_3_condition

    def _query_data(
        self,
        settings: tuple[int, int, int, int, int],
        level: int,
        brand: Optional[str],
        item_name: Optional[str],
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> list[DataclassBase]:
        """按原有阈值筛选滞销分组，并按层级输出汇总或区间明细。"""
        unsalable_data = self._database_plugin_controller.get_unsalable_data()
        matched = [
            each
            for each in unsalable_data
            if self._matches_threshold(each, settings)
        ]
        if level == 2:
            return self._build_detail_rows(
                matched, brand, item_name, limit=limit, offset=offset
            )
        return self._build_summary_rows(matched, limit=limit, offset=offset)

    def _build_summary_rows(
        self,
        matched: list[UnsalableDataclass],
        limit: Optional[int],
        offset: Optional[int],
    ) -> list[DataclassBase]:
        """把命中的批次分组按品牌与产品名称汇总。"""
        grouped: dict[tuple[str, str], list[int]] = {}
        for each in matched:
            key = (each.品牌名称, each.商品名称)
            value = grouped.setdefault(key, [0, 0, 0])
            value[0] += 1
            value[1] += each.库存量
            value[2] += each.总数
        summary_rows = [
            UnsalableSummaryDataclass(
                品牌名称=brand,
                产品名称=item_name,
                批次数=values[0],
                滞销件数=values[1],
                总数=values[2],
            )
            for (brand, item_name), values in grouped.items()
        ]
        summary_rows.sort(
            key=lambda row: (-row.滞销件数, row.品牌名称, row.产品名称)
        )
        self.total_count = len(summary_rows)
        self.total_pages = max(1, math.ceil(self.total_count / self.per_page_count))
        start = offset or 0
        end = start + limit if limit is not None else None
        page_rows: list[DataclassBase] = []
        page_rows.extend(summary_rows[start:end])
        return page_rows

    def _build_detail_rows(
        self,
        matched: list[UnsalableDataclass],
        brand: Optional[str],
        item_name: Optional[str],
        limit: Optional[int],
        offset: Optional[int],
    ) -> list[DataclassBase]:
        """把选中品牌产品下的命中批次展开为 EAN13 连续区间。"""
        if brand is None or item_name is None:
            self.total_count = 0
            self.total_pages = 1
            return []
        selected = [
            each
            for each in matched
            if each.品牌名称 == brand and each.商品名称 == item_name
        ]
        metrics_by_batch = {each.批次编号: each for each in selected}
        raw_rows, total_count = self._database_plugin_controller.get_unsold_ranges(
            brand,
            item_name,
            list(metrics_by_batch),
            limit=limit,
            offset=offset,
        )
        self.total_count = total_count
        self.total_pages = max(1, math.ceil(total_count / self.per_page_count))
        detail_rows: list[DataclassBase] = []
        for batch_serial, batch_time, start_id, end_id, item_count in raw_rows:
            group = metrics_by_batch.get(batch_serial)
            if group is None:
                continue
            detail_rows.append(
                UnsalableDetailDataclass(
                    批次编号=batch_serial,
                    入库日期=batch_time.date(),
                    入库天数=group.入库天数,
                    库存量=group.库存量,
                    总数=group.总数,
                    存货率=group.存货率,
                    起始EAN13=convert.EAN13Converter.convert_id_to_ean13(
                        int(start_id)
                    ),
                    结束EAN13=convert.EAN13Converter.convert_id_to_ean13(
                        int(end_id)
                    ),
                    件数=int(item_count),
                )
            )
        return detail_rows

    def get_range_selection(self, row: DataclassBase) -> Optional[RangeSelection]:
        if not isinstance(row, UnsalableDetailDataclass):
            return None
        return self._make_range_selection(
            row.起始EAN13,
            row.结束EAN13,
            row.件数,
            f"{self.get_breadcrumb_text()} · 批次 {row.批次编号}",
        )

    def get_description(self) -> str:
        return (
            "该插件用于筛选滞销商品,逻辑为根据批次,品牌,商品名称进行分组筛选\n"
            "先按品牌与产品名称汇总,点击后查看批次详情与 EAN13 区间\n"
            "其中存货率为(库存量/总量)的百分比,存放天数为从入库开始到今天为止的天数"
        )

    def get_custom_widget(self) -> QWidget:
        self._custom_widget = UnsalableWidget()
        self.custom_widget = self._custom_widget
        return self._custom_widget

    def _initialize(self) -> None:
        self._custom_widget = UnsalableWidget()
        self.custom_widget = self._custom_widget
        self._database_plugin_controller = DatabasePluginController()

    def _connect_signals(self) -> None: ...


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    unsalable_plugin = UnsalablePlugin()
    window = unsalable_plugin.get_custom_widget()
    window.show()
    # print(DatabasePluginManager.get_all_plugins())
    print(unsalable_plugin.get_data())
    app.exec()
