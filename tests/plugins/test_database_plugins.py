"""数据库插件两级分级查看、EAN13 连续区间与自定义控件测试。"""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QDate

from src.common.plugins.database_plugins.basic_search_plugin import BasicSearchPlugin
from src.common.plugins.database_plugins.inventory_summary_plugin import (
    InventorySummaryPlugin,
)
from src.common.plugins.database_plugins.out_of_stock_plugin import (
    OutOfStockPlugin,
    OutOfStockWidget,
)
from src.common.plugins.database_plugins.return_times_plugin import (
    CustomWidget,
    ReturnTimesPlugin,
)
from src.common.plugins.database_plugins.unsalable_plugin import (
    UnsalablePlugin,
    UnsalableWidget,
)
from src.core.wms_dataclass import (
    InventoryBatchSummaryDataclass,
    InventorySummaryDataclass,
    InventoryWaveSummaryDataclass,
    OutOfStockDataclass,
    OutOfStockDetailDataclass,
    OutOfStockSummaryDataclass,
    ReturnTimesDetailDataclass,
    ReturnTimesSummaryDataclass,
    UnsalableDataclass,
    UnsalableDetailDataclass,
    UnsalableSummaryDataclass,
)


class TestBasicSearchPlugin:
    def test_custom_widget_controls_and_reset(self, qapp):
        from src.view.component_view.basic_search_plugin_component_view import (
            BasicSearchPluginComponentView,
        )

        view = BasicSearchPluginComponentView()
        view.get_ean13_le().setText("0000000000017")
        view.get_name_le().setText("衣")
        view.get_brand_le().setText("牌")
        view.get_batch_le().setText("202401001")
        view.get_wave_le().setText("20240101001")
        view.get_price_sb().setValue(100)
        view.get_price_operation_cb().setCurrentIndex(1)
        view.get_price_enable_sb().setChecked(True)
        view.get_storage_days_sb().setValue(5)
        view.get_storage_days_operation_cb().setCurrentIndex(2)
        view.get_storage_days_enable_sb().setChecked(True)
        view.get_sort_column_cb().setCurrentIndex(2)
        view.get_sort_order_cb().setCurrentIndex(1)
        view.get_sort_enable_sb().setChecked(True)
        view.get_retype_btn().click()
        assert view.get_ean13_le().text() == ""
        assert view.get_name_le().text() == ""
        assert view.get_brand_le().text() == ""
        assert view.get_batch_le().text() == ""
        assert view.get_wave_le().text() == ""
        assert view.get_price_sb().value() == 0
        assert view.get_price_operation_cb().currentIndex() == 0
        assert view.get_storage_days_sb().value() == 0
        assert view.get_storage_days_operation_cb().currentIndex() == 0
        assert view.get_price_enable_sb().isChecked() is False
        assert view.get_storage_days_enable_sb().isChecked() is False
        assert view.get_sort_column_cb().currentIndex() == 0
        assert view.get_sort_order_cb().currentIndex() == 0
        assert view.get_sort_enable_sb().isChecked() is False
        assert not view.get_hide_sold_item_cb().isChecked()
        assert not view.get_hide_had_returns_item_cb().isChecked()
        view.get_hide_sold_item_cb().setChecked(True)
        view.get_hide_had_returns_item_cb().setChecked(True)
        view.get_retype_btn().click()
        assert view.get_hide_sold_item_cb().isChecked() is False
        assert view.get_hide_had_returns_item_cb().isChecked() is False
        # getter 方法覆盖
        assert view.get_hide_sold_item_cb() is not None
        assert view.get_hide_had_returns_item_cb() is not None
        assert view.get_retype_btn() is not None

    def test_plugin_data_and_description(self, qapp, inventory_factory):
        inventory_factory(item_name="衣", brand="牌", price=10.0)
        plugin = BasicSearchPlugin()
        widget = plugin.get_custom_widget()
        assert widget is plugin.custom_widget
        assert "基础搜索" in plugin.get_description()
        rows = plugin.get_data(limit=10, offset=0)
        assert len(rows) == 1
        assert plugin.total_pages == 1
        BasicSearchPlugin.set_current_page(2)
        assert BasicSearchPlugin.current_page == 2
        # 初始化时已创建 custom_widget 与 controller
        assert plugin._database_plugin_controller is not None

    def test_bind_query_action_notified_by_reset(self, qapp):
        plugin = BasicSearchPlugin()
        widget = plugin.get_custom_widget()
        calls: list[bool] = []
        plugin.bind_query_action(lambda: calls.append(True))
        widget.get_retype_btn().click()
        assert len(calls) == 1

    def test_create_query_task_captures_widget_condition_on_main_thread(
        self, qapp, inventory_factory
    ):
        inventory_factory(item_name="甲衣", brand="牌", price=10.0)
        inventory_factory(item_name="乙衣", brand="牌", price=20.0)
        plugin = BasicSearchPlugin()
        widget = plugin.get_custom_widget()
        plugin.custom_widget = widget
        widget.get_name_le().setText("甲衣")
        task = plugin.create_query_task(limit=10, offset=0)
        # 任务创建后在主线程修改界面条件，不影响已采集的后台任务
        widget.get_name_le().setText("乙衣")
        outcome = task()
        assert [row.商品名称 for row in outcome.rows] == ["甲衣"]
        assert outcome.total_pages == 1
        assert outcome.total_count == 1


class TestInventorySummaryPlugin:
    def test_mode_widget_switch_emits_signal(self, qapp):
        from src.view.component_view.inventory_summary_plugin_component_view import (
            InventorySummaryPluginComponentView,
        )

        view = InventorySummaryPluginComponentView()
        events: list[bool] = []
        view.query_changed.connect(lambda: events.append(True))
        assert view.get_view_mode() == view.BATCH_MODE
        assert view.is_wave_mode() is False
        view.get_mode_combo().setCurrentIndex(1)
        assert view.is_wave_mode() is True
        assert len(events) == 1
        assert view.get_mode_combo().count() == 2

    def test_summary_batch_wave_ranges_and_expand(
        self, qapp, batch_factory, wave_factory, inventory_factory, ean13_of
    ):
        b1 = batch_factory(
            "202401001", created_time=datetime(2024, 1, 10, 12, 0, 0)
        )
        b2 = batch_factory(
            "202401002", created_time=datetime(2024, 1, 11, 12, 0, 0)
        )
        w1 = wave_factory(
            "20240101001", created_time=datetime(2024, 1, 12, 9, 0, 0)
        )
        # A / T恤：id 1、2、3 连续（2 已售）；id 5 缺口后单独；id 6 另一个批次
        inventory_factory(
            item_id=1, item_name="T恤", brand="A", batch=b1, is_sold=0
        )
        inventory_factory(
            item_id=2,
            item_name="T恤",
            brand="A",
            batch=b1,
            is_sold=1,
            wave=w1,
        )
        inventory_factory(
            item_id=3, item_name="T恤", brand="A", batch=b1, is_sold=0
        )
        inventory_factory(
            item_id=5, item_name="T恤", brand="A", batch=b1, is_sold=0
        )
        inventory_factory(
            item_id=6, item_name="T恤", brand="A", batch=b2, is_sold=0
        )
        inventory_factory(
            item_id=7, item_name="外套", brand="B", batch=b1, is_sold=0
        )

        plugin = InventorySummaryPlugin()
        rows = plugin.get_data(limit=10, offset=0)
        assert isinstance(rows[0], InventorySummaryDataclass)
        assert [(r.品牌名称, r.产品名称, r.总件数, r.在库件数, r.已售件数) for r in rows] == [
            ("A", "T恤", 5, 4, 1),
            ("B", "外套", 1, 1, 0),
        ]
        assert plugin.total_count == 2

        # 分页按分组成立
        plugin.per_page_count = 1
        first_page = plugin.get_data(limit=1, offset=0)
        second_page = plugin.get_data(limit=1, offset=1)
        assert [r.产品名称 for r in first_page] == ["T恤"]
        assert [r.产品名称 for r in second_page] == ["外套"]
        assert plugin.total_pages == 2
        plugin.per_page_count = 10

        assert plugin.enter_group(rows[0]) is True
        assert plugin.is_detail_level() is True
        assert plugin.get_breadcrumb_text() == "A / T恤"
        assert plugin.get_table_dataclass() is InventoryBatchSummaryDataclass

        batch_rows = plugin.get_data(limit=10, offset=0)
        assert all(
            isinstance(row, InventoryBatchSummaryDataclass) for row in batch_rows
        )
        assert [
            (
                row.批次编号,
                row.入库日期,
                row.起始EAN13,
                row.结束EAN13,
                row.件数,
                row.在库件数,
                row.已售件数,
            )
            for row in batch_rows
        ] == [
            (
                "202401002",
                date(2024, 1, 11),
                ean13_of(6),
                ean13_of(6),
                1,
                1,
                0,
            ),
            (
                "202401001",
                date(2024, 1, 10),
                ean13_of(1),
                ean13_of(3),
                3,
                2,
                1,
            ),
            (
                "202401001",
                date(2024, 1, 10),
                ean13_of(5),
                ean13_of(5),
                1,
                1,
                0,
            ),
        ]

        selection = plugin.get_range_selection(batch_rows[1])
        assert selection is not None
        assert (selection.start_id, selection.end_id, selection.count) == (1, 3, 3)
        assert selection.start_ean13 == ean13_of(1)
        assert selection.end_ean13 == ean13_of(3)
        assert "批次 202401001" in selection.title
        detail_outcome = plugin.create_range_detail_task(selection)()
        assert [row.EAN13码 for row in detail_outcome.rows] == [
            ean13_of(1),
            ean13_of(2),
            ean13_of(3),
        ]
        assert [row.是否售出 for row in detail_outcome.rows] == [False, True, False]
        assert detail_outcome.total_count == 3
        assert detail_outcome.total_pages == 1
        filtered_outcome = plugin.create_range_detail_task(
            selection, limit=10, offset=0, ean13_filter=ean13_of(2)
        )()
        assert [row.EAN13码 for row in filtered_outcome.rows] == [ean13_of(2)]
        assert filtered_outcome.total_count == 1
        assert filtered_outcome.total_pages == 1

        # 切换按波次归类：已售按波次，未出库归入「未出库」并按连续性合并 5~6
        plugin.custom_widget.get_mode_combo().setCurrentIndex(1)
        assert plugin.get_table_dataclass() is InventoryWaveSummaryDataclass
        wave_rows = plugin.get_data(limit=10, offset=0)
        assert all(
            isinstance(row, InventoryWaveSummaryDataclass) for row in wave_rows
        )
        assert [
            (
                row.波次编号,
                row.出库日期,
                row.起始EAN13,
                row.结束EAN13,
                row.件数,
            )
            for row in wave_rows
        ] == [
            ("20240101001", date(2024, 1, 12), ean13_of(2), ean13_of(2), 1),
            ("未出库", None, ean13_of(1), ean13_of(1), 1),
            ("未出库", None, ean13_of(3), ean13_of(3), 1),
            ("未出库", None, ean13_of(5), ean13_of(6), 2),
        ]
        assert plugin.back_to_summary() is True
        assert plugin.current_level == 1
        assert plugin.get_table_dataclass() is InventorySummaryDataclass
        assert "库存汇总" in plugin.get_description()


class TestUnsalablePlugin:
    def test_widget_defaults_and_validation_rules(self, qapp):
        widget = UnsalableWidget()
        assert widget.first_stage_day_spin_box.value() == 3
        assert widget.first_state_value_spin_box.value() == 80
        assert widget.second_stage_day_spin_box.value() == 7
        assert widget.second_state_value_spin_box.value() == 70
        assert widget.third_stage_day_spin_box.value() == 30

        widget.first_stage_day_spin_box.setValue(8)
        assert widget.second_stage_day_spin_box.value() == 9

        widget.second_stage_day_spin_box.setValue(31)
        assert widget.third_stage_day_spin_box.value() == 32

        widget.first_state_value_spin_box.setValue(60)
        assert widget.second_state_value_spin_box.value() == 59

    def test_summary_threshold_filter_and_detail_ranges(
        self, qapp, monkeypatch, ean13_of
    ):
        plugin = UnsalablePlugin()
        widget = plugin.get_custom_widget()
        plugin.custom_widget = widget
        rows = [
            UnsalableDataclass("衣", "A", "202401001", 4, 8, 10, 80.0),
            UnsalableDataclass("裤", "A", "202401002", 8, 7, 10, 70.0),
            UnsalableDataclass("衣", "B", "202401003", 30, 9, 10, 90.0),
            UnsalableDataclass("否", "A", "202401004", 1, 1, 10, 10.0),
        ]
        monkeypatch.setattr(
            plugin._database_plugin_controller, "get_unsalable_data", lambda: rows
        )
        plugin.per_page_count = 2
        result = plugin.get_data(limit=2, offset=0)
        assert all(isinstance(row, UnsalableSummaryDataclass) for row in result)
        assert [
            (r.品牌名称, r.产品名称, r.批次数, r.滞销件数, r.总数)
            for r in result
        ] == [
            ("B", "衣", 1, 9, 10),
            ("A", "衣", 1, 8, 10),
        ]
        assert plugin.total_count == 3
        assert plugin.total_pages == 2

        second_page = plugin.get_data(limit=2, offset=2)
        assert [(r.品牌名称, r.产品名称) for r in second_page] == [("A", "裤")]
        outcome = plugin.create_query_task(limit=None, offset=None)()
        assert [(r.品牌名称, r.产品名称) for r in outcome.rows] == [
            ("B", "衣"),
            ("A", "衣"),
            ("A", "裤"),
        ]
        assert outcome.total_count == 3
        assert outcome.total_pages == 2
        assert "滞销商品" in plugin.get_description()

        # 下钻 A / 衣：按命中的批次查询未售 EAN13 区间
        batch_time = datetime(2024, 1, 10, 12, 0, 0)
        monkeypatch.setattr(
            plugin._database_plugin_controller,
            "get_unsold_ranges",
            lambda *args, **kwargs: (
                [
                    ("202401001", batch_time, 1, 3, 3),
                    ("202401001", batch_time, 5, 9, 5),
                ],
                2,
            ),
        )
        group_row = UnsalableSummaryDataclass("A", "衣", 1, 8, 10)
        assert plugin.enter_group(group_row) is True
        assert plugin.get_table_dataclass() is UnsalableDetailDataclass
        detail_rows = plugin.get_data(limit=10, offset=0)
        first = detail_rows[0]
        assert isinstance(first, UnsalableDetailDataclass)
        assert first.批次编号 == "202401001"
        assert first.入库日期 == date(2024, 1, 10)
        assert first.入库天数 == 4
        assert first.库存量 == 8
        assert first.总数 == 10
        assert first.存货率 == 80.0
        assert first.起始EAN13 == ean13_of(1)
        assert first.结束EAN13 == ean13_of(3)
        assert first.件数 == 3
        second = detail_rows[1]
        assert (second.起始EAN13, second.结束EAN13, second.件数) == (
            ean13_of(5),
            ean13_of(9),
            5,
        )
        assert plugin.total_count == 2
        selection = plugin.get_range_selection(first)
        assert selection is not None
        assert (selection.start_id, selection.end_id, selection.count) == (1, 3, 3)
        assert plugin.get_range_selection(group_row) is None


class TestOutOfStockPlugin:
    def test_widget_defaults_and_validation_rules(self, qapp):
        widget = OutOfStockWidget()
        assert widget.first_stage_day_spin_box.value() == 3
        assert widget.first_state_value_spin_box.value() == 50
        assert widget.second_stage_day_spin_box.value() == 7
        assert widget.second_state_value_spin_box.value() == 30

        widget.first_stage_day_spin_box.setValue(8)
        assert widget.second_stage_day_spin_box.value() == 9

        widget.first_state_value_spin_box.setValue(20)
        assert widget.second_state_value_spin_box.value() == 19

    def test_summary_threshold_filter_and_detail_ranges(
        self, qapp, monkeypatch, ean13_of
    ):
        plugin = OutOfStockPlugin()
        widget = plugin.get_custom_widget()
        plugin.custom_widget = widget
        rows = [
            OutOfStockDataclass("一", "牌", "1", 2, 40, 100, 80.0),
            OutOfStockDataclass("二", "牌", "2", 5, 60, 100, 25.0),
            OutOfStockDataclass("否", "牌", "3", 8, 60, 100, 60.0),
        ]
        monkeypatch.setattr(
            plugin._database_plugin_controller, "get_out_of_stock_data", lambda: rows
        )
        plugin.per_page_count = 1
        result = plugin.get_data(limit=1, offset=0)
        assert all(isinstance(row, OutOfStockSummaryDataclass) for row in result)
        assert [
            (r.品牌名称, r.产品名称, r.批次数, r.脱销件数, r.总数)
            for r in result
        ] == [("牌", "二", 1, 60, 100)]
        assert plugin.total_count == 2
        assert plugin.total_pages == 2
        second_page = plugin.get_data(limit=1, offset=1)
        assert [(r.品牌名称, r.产品名称) for r in second_page] == [("牌", "一")]
        outcome = plugin.create_query_task(limit=None, offset=None)()
        assert [(r.品牌名称, r.产品名称) for r in outcome.rows] == [
            ("牌", "二"),
            ("牌", "一"),
        ]
        assert outcome.total_count == 2
        assert "脱销商品" in plugin.get_description()

        batch_time = datetime(2024, 2, 1, 8, 0, 0)
        monkeypatch.setattr(
            plugin._database_plugin_controller,
            "get_unsold_ranges",
            lambda *args, **kwargs: ([("2", batch_time, 7, 7, 1)], 1),
        )
        group_row = OutOfStockSummaryDataclass("牌", "二", 1, 60, 100)
        assert plugin.enter_group(group_row) is True
        assert plugin.get_table_dataclass() is OutOfStockDetailDataclass
        detail_rows = plugin.get_data(limit=10, offset=0)
        assert len(detail_rows) == 1
        detail = detail_rows[0]
        assert isinstance(detail, OutOfStockDetailDataclass)
        assert detail.批次编号 == "2"
        assert detail.入库日期 == date(2024, 2, 1)
        assert (detail.起始EAN13, detail.结束EAN13, detail.件数) == (
            ean13_of(7),
            ean13_of(7),
            1,
        )
        assert plugin.get_range_selection(detail) is not None


class TestReturnTimesPlugin:
    def test_custom_widget_buttons(self, qapp):
        widget = CustomWidget()
        widget.start_setting_btn.click()
        assert widget.start_calendar_picker.getDate() == QDate(2000, 1, 1)
        widget.end_calendar_btn.click()
        today = datetime.today()
        assert widget.end_calendar_picker.getDate() == QDate(
            today.year, today.month, today.day
        )
        assert widget.start_calendar_picker.getDate() == QDate(
            today.year, today.month, today.day
        )

    def test_summary_date_branches_and_pagination(
        self, qapp, inventory_factory, ean13_of
    ):
        inv1 = inventory_factory(item_name="A", return_times=1)
        inv2 = inventory_factory(item_name="B", return_times=2)
        inv1.batch.created_time = datetime(2024, 1, 10, 12, 0, 0)
        inv2.batch.created_time = datetime(2024, 3, 10, 12, 0, 0)
        from src.common.database import Session

        Session.commit()

        plugin = ReturnTimesPlugin()
        widget = plugin.get_custom_widget()
        plugin._custom_widget = widget
        plugin.custom_widget = widget
        assert "查看退货" in plugin.get_description()

        # 两个日期都无效 → 返回全部汇总
        all_rows = plugin.get_data()
        assert all(isinstance(row, ReturnTimesSummaryDataclass) for row in all_rows)
        assert [r.产品名称 for r in all_rows] == ["B", "A"]

        # 起始有效、结束无效 → 仍返回全部
        widget.start_calendar_picker.setDate(QDate(2024, 1, 1))
        assert len(plugin.get_data()) == 2

        widget.end_calendar_picker.setDate(QDate(2024, 1, 31))
        result = plugin.get_data()
        assert [(r.品牌名称, r.产品名称, r.退货件数, r.累计退货次数) for r in result] == [
            ("测试品牌", "A", 1, 1)
        ]

        widget.start_calendar_picker.setDate(QDate(2024, 12, 31))
        widget.end_calendar_picker.setDate(QDate(2024, 1, 1))
        result2 = plugin.get_data()
        assert {r.产品名称 for r in result2} == {"A", "B"}

        widget.start_calendar_picker.setDate(QDate(2024, 1, 1))
        widget.end_calendar_picker.setDate(QDate(2024, 12, 31))
        result3 = plugin.get_data()
        assert [r.产品名称 for r in result3] == ["B", "A"]

        plugin.per_page_count = 1
        page1 = plugin.get_data(limit=1, offset=0)
        assert [r.产品名称 for r in page1] == ["B"]
        assert plugin.total_count == 2
        assert plugin.total_pages == 2
        page2 = plugin.get_data(limit=1, offset=1)
        assert [r.产品名称 for r in page2] == ["A"]
        outcome = plugin.create_query_task(limit=None, offset=None)()
        assert [r.产品名称 for r in outcome.rows] == ["B", "A"]
        assert outcome.total_count == 2
        assert outcome.total_pages == 2

        # 下钻到 A：区间行展示完整 EAN13 与入库日期
        group_row = ReturnTimesSummaryDataclass("测试品牌", "A", 1, 1)
        assert plugin.enter_group(group_row) is True
        assert plugin.get_table_dataclass() is ReturnTimesDetailDataclass
        detail_rows = plugin.get_data(limit=10, offset=0)
        assert len(detail_rows) == 1
        detail = detail_rows[0]
        assert isinstance(detail, ReturnTimesDetailDataclass)
        assert detail.批次编号 == inv1.batch.batch_serial_number
        assert detail.入库日期 == date(2024, 1, 10)
        assert detail.起始EAN13 == ean13_of(inv1.id)
        assert detail.结束EAN13 == ean13_of(inv1.id)
        assert detail.件数 == 1
        assert detail.退货次数合计 == 1
        assert plugin.get_range_selection(detail) is not None

    def test_detail_ranges_continuous_and_gap_with_real_sql(
        self, qapp, batch_factory, inventory_factory, ean13_of
    ):
        batch = batch_factory(
            "202402001", created_time=datetime(2024, 2, 2, 10, 0, 0)
        )
        # 10、11、12 连续且有退货；13 无退货形成缺口；14 单独有退货
        for item_id, return_times in [(10, 1), (11, 1), (12, 2), (13, 0), (14, 1)]:
            inventory_factory(
                item_id=item_id,
                item_name="衣",
                brand="牌",
                batch=batch,
                return_times=return_times,
            )
        plugin = ReturnTimesPlugin()
        plugin.per_page_count = 10
        plugin.enter_group(ReturnTimesSummaryDataclass("牌", "衣", 4, 5))
        rows = plugin.get_data(limit=10, offset=0)
        assert [
            (
                row.批次编号,
                row.入库日期,
                row.起始EAN13,
                row.结束EAN13,
                row.件数,
                row.退货次数合计,
            )
            for row in rows
        ] == [
            (
                "202402001",
                date(2024, 2, 2),
                ean13_of(10),
                ean13_of(12),
                3,
                4,
            ),
            (
                "202402001",
                date(2024, 2, 2),
                ean13_of(14),
                ean13_of(14),
                1,
                1,
            ),
        ]
        assert plugin.total_count == 2

    def test_unsold_ranges_sql_splits_on_sold_gap(
        self, qapp, batch_factory, inventory_factory, ean13_of
    ):
        batch = batch_factory(
            "202403001", created_time=datetime(2024, 3, 3, 10, 0, 0)
        )
        for item_id, is_sold in [(20, 0), (21, 0), (22, 1), (23, 0)]:
            inventory_factory(
                item_id=item_id,
                item_name="衣",
                brand="牌",
                batch=batch,
                is_sold=is_sold,
            )
        plugin = UnsalablePlugin()
        rows, total = plugin._database_plugin_controller.get_unsold_ranges(
            "牌",
            "衣",
            ["202403001"],
            limit=10,
            offset=0,
        )
        assert total == 2
        assert rows == [
            ("202403001", datetime(2024, 3, 3, 10, 0, 0), 20, 21, 2),
            ("202403001", datetime(2024, 3, 3, 10, 0, 0), 23, 23, 1),
        ]
