"""DatabasePluginController 查询条件与插件数据源测试。"""

from __future__ import annotations

from datetime import datetime

import pytest

from src.common.database.controller.database_plugin_controller import (
    DatabasePluginController,
)
from src.core.enums import BasicSearchCombboxOperationEnum
from src.core.wms_dataclass import (
    BasicSearchParameterDataclass,
    InventoryBatchSummaryDataclass,
    InventoryWaveSummaryDataclass,
)


class FakeDateTime(datetime):
    """固定 now() 时间的 datetime 子类。"""

    fixed = datetime(2024, 6, 15, 10, 0, 0)

    @classmethod
    def now(cls, tz=None):
        return cls.fixed


@pytest.fixture
def fixed_now(monkeypatch):
    import src.common.database.controller.database_plugin_controller as mod

    monkeypatch.setattr(mod, "datetime", FakeDateTime)
    return FakeDateTime.fixed


@pytest.fixture
def search_data(fixed_now, batch_factory, wave_factory, inventory_factory):
    b1 = batch_factory("202401001", created_time=datetime(2024, 6, 12, 12, 0, 0))
    b2 = batch_factory("202401002", created_time=datetime(2024, 6, 8, 12, 0, 0))
    b3 = batch_factory("202401003", created_time=datetime(2024, 5, 1, 12, 0, 0))
    w1 = wave_factory("20240613001", created_time=datetime(2024, 6, 13, 10, 0, 0))
    w2 = wave_factory("20240601002", created_time=datetime(2024, 6, 1, 10, 0, 0))
    inv1 = inventory_factory(
        item_name="T恤", brand="NIKE", price=100.0, batch=b1, is_sold=0, return_times=0
    )
    inv2 = inventory_factory(
        item_name="T恤",
        brand="NIKE",
        price=200.0,
        batch=b1,
        is_sold=1,
        return_times=1,
        wave=w1,
    )
    inv3 = inventory_factory(
        item_name="外套",
        brand="Adidas",
        price=300.0,
        batch=b2,
        is_sold=1,
        return_times=2,
        wave=w2,
    )
    inv4 = inventory_factory(
        item_name="裤子", brand="NIKE", price=50.0, batch=b3, is_sold=0, return_times=0
    )
    inv5 = inventory_factory(
        item_name="帽子",
        brand="adidas",
        price=150.0,
        batch=b3,
        is_sold=0,
        return_times=1,
    )
    return {
        "b1": b1,
        "b2": b2,
        "b3": b3,
        "w1": w1,
        "w2": w2,
        "inv1": inv1,
        "inv2": inv2,
        "inv3": inv3,
        "inv4": inv4,
        "inv5": inv5,
    }


class TestUnsalableAndOutOfStockData:
    def test_unsalable_and_out_of_stock_grouping(self, search_data, fixed_now):
        ctrl = DatabasePluginController()
        rows = ctrl.get_unsalable_data()
        assert len(rows) == 3
        by_name = {row.商品名称: row for row in rows}
        assert by_name["T恤"].品牌名称 == "NIKE"
        assert by_name["T恤"].批次编号 == "202401001"
        assert by_name["T恤"].入库天数 == 3
        assert by_name["T恤"].库存量 == 1
        assert by_name["T恤"].总数 == 2
        assert by_name["T恤"].存货率 == 50.0
        assert by_name["裤子"].入库天数 == 45
        assert by_name["裤子"].存货率 == 100.0
        # 全部售出的分组成交不会出现在未售出数据源中
        assert "外套" not in by_name

        out_rows = ctrl.get_out_of_stock_data()
        assert {row.商品名称 for row in out_rows} == {"T恤", "裤子", "帽子"}

        # 带分页参数也能执行
        limited = ctrl.get_unsalable_data(limit=1, offset=0)
        assert len(limited) <= 3
        limited_out = ctrl.get_out_of_stock_data(limit=1, offset=0)
        assert len(limited_out) <= 3


class TestReturnData:
    def test_empty_returns_empty_list(self):
        assert DatabasePluginController().get_return_data() == []

    def test_filter_sort_limit_and_fields(self, search_data, ean13_of):
        ctrl = DatabasePluginController()
        rows = ctrl.get_return_data()
        assert len(rows) == 3
        assert rows[0].退货次数 == 2
        assert rows[0].商品名称 == "外套"
        assert rows[0].品牌名称 == "Adidas"
        assert rows[0].批次编号 == "202401002"
        assert rows[0].入库时间 == datetime(2024, 6, 8, 12, 0, 0)
        assert rows[0].Ean13码 == ean13_of(search_data["inv3"].id)
        limited = ctrl.get_return_data(limit=1, offset=0)
        assert len(limited) == 1
        offset_rows = ctrl.get_return_data(limit=10, offset=1)
        assert len(offset_rows) == 2

    def test_return_data_date_filter_and_total(self, search_data):
        from datetime import date

        ctrl = DatabasePluginController()
        assert ctrl.get_return_data_total() == 3
        rows = ctrl.get_return_data(
            start_date=date(2024, 6, 1), end_date=date(2024, 6, 30)
        )
        assert {row.商品名称 for row in rows} == {"T恤", "外套"}
        assert ctrl.get_return_data_total(date(2024, 6, 1), date(2024, 6, 30)) == 2
        assert (
            ctrl.get_return_data_total(date(2024, 1, 1), date(2024, 1, 31)) == 0
        )


class TestBasicSearch:
    def test_default_returns_all_and_fields(self, search_data, ean13_of):
        ctrl = DatabasePluginController()
        rows = ctrl.get_basic_search_data(BasicSearchParameterDataclass())
        assert len(rows) == 5
        by_ean = {row.Ean13码: row for row in rows}
        row1 = by_ean[ean13_of(search_data["inv1"].id)]
        assert row1.商品名称 == "T恤"
        assert row1.品牌名称 == "NIKE"
        assert row1.价格 == 100.0
        assert row1.批次编号 == "202401001"
        assert row1.入库时间 == datetime(2024, 6, 12, 12, 0, 0)
        assert row1.入库天数 == 2
        assert row1.退货次数 == 0
        assert row1.是否售出 is False
        assert row1.波次编号 == ""
        assert row1.出库时间 is None
        row3 = by_ean[ean13_of(search_data["inv3"].id)]
        assert row3.波次编号 == "20240601002"
        assert row3.出库时间 == datetime(2024, 6, 1, 10, 0, 0)
        assert row3.是否售出 is True

    def test_total_and_pagination(self, search_data):
        ctrl = DatabasePluginController()
        param = BasicSearchParameterDataclass(name="T")
        assert ctrl.get_basic_search_total(param) == 2
        page = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(), limit=2, offset=1
        )
        assert len(page) == 2

    def test_ean13_name_brand_filters(self, search_data, ean13_of):
        ctrl = DatabasePluginController()
        row = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(ean13=ean13_of(search_data["inv1"].id))
        )
        assert len(row) == 1 and row[0].商品名称 == "T恤"
        assert (
            ctrl.get_basic_search_data(BasicSearchParameterDataclass(name="T"))
            and len(ctrl.get_basic_search_data(BasicSearchParameterDataclass(name="T")))
            == 2
        )
        assert (
            len(ctrl.get_basic_search_data(BasicSearchParameterDataclass(brand="NIKE")))
            == 3
        )
        assert (
            len(ctrl.get_basic_search_data(BasicSearchParameterDataclass(brand="nike")))
            == 0
        )

    @pytest.mark.parametrize(
        ("operation", "price", "has_price", "expected"),
        [
            (BasicSearchCombboxOperationEnum.Equal, 100.0, True, {"T恤"}),
            (BasicSearchCombboxOperationEnum.Greater, 150.0, True, {"T恤", "外套"}),
            (BasicSearchCombboxOperationEnum.Less, 150.0, True, {"T恤", "裤子"}),
            (
                BasicSearchCombboxOperationEnum.Equal,
                100.0,
                False,
                {"T恤", "外套", "裤子", "帽子"},
            ),
            (
                BasicSearchCombboxOperationEnum.Greater,
                150.0,
                False,
                {"T恤", "外套", "裤子", "帽子"},
            ),
            (
                BasicSearchCombboxOperationEnum.Less,
                150.0,
                False,
                {"T恤", "外套", "裤子", "帽子"},
            ),
            (None, 100.0, True, {"T恤", "外套", "裤子", "帽子"}),
        ],
    )
    def test_price_filter_branches(
        self, search_data, operation, price, has_price, expected
    ):
        ctrl = DatabasePluginController()
        rows = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                price_operation=operation, price=price, has_price=has_price
            )
        )
        # 按价格过滤时 T恤有两条记录（100 与 200），统一用名称集合断言
        assert {r.商品名称 for r in rows} == expected

    def test_batch_and_wave_filters(self, search_data):
        ctrl = DatabasePluginController()
        rows = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(batch_serial_number="202401002")
        )
        assert [r.商品名称 for r in rows] == ["外套"]
        rows_wave = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(wave_serial_number="20240613001")
        )
        assert [r.商品名称 for r in rows_wave] == ["T恤"]

    @pytest.mark.parametrize(
        ("operation", "days", "expected_names"),
        [
            (BasicSearchCombboxOperationEnum.Equal, 2, {"T恤"}),
            (BasicSearchCombboxOperationEnum.Equal, 0, set()),
            (BasicSearchCombboxOperationEnum.Greater, 4, {"外套", "裤子", "帽子"}),
            (BasicSearchCombboxOperationEnum.Less, 10, {"T恤", "外套"}),
        ],
    )
    def test_storage_days_filter(
        self, search_data, fixed_now, operation, days, expected_names
    ):
        ctrl = DatabasePluginController()
        rows = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_storage_days=True,
                storage_days=days,
                storage_days_operation=operation,
            )
        )
        assert {r.商品名称 for r in rows} == expected_names

    def test_storage_days_operation_none(self, search_data, fixed_now):
        ctrl = DatabasePluginController()
        rows = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_storage_days=True, storage_days=1, storage_days_operation=None
            )
        )
        assert len(rows) == 5

    def test_hide_checkboxes(self, search_data):
        ctrl = DatabasePluginController()
        assert {
            r.商品名称
            for r in ctrl.get_basic_search_data(
                BasicSearchParameterDataclass(hide_sold_item=True)
            )
        } == {"T恤", "裤子", "帽子"}
        # 隐藏有退货的记录；T恤中 200 元那条退货次数为 1 会被隐藏，100 元那条保留
        rows = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(hide_has_return_item=True)
        )
        assert {r.商品名称 for r in rows} == {"T恤", "裤子"}
        rows_both = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                hide_sold_item=True, hide_has_return_item=True
            )
        )
        assert {r.商品名称 for r in rows_both} == {"T恤", "裤子"}

    def test_sort_asc_and_desc(self, search_data):
        ctrl = DatabasePluginController()
        asc = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_sort=True, sort_by="价格", sort_order="升序"
            )
        )
        assert [r.价格 for r in asc] == [50.0, 100.0, 150.0, 200.0, 300.0]
        desc = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_sort=True, sort_by="价格", sort_order="降序"
            )
        )
        assert [r.价格 for r in desc] == [300.0, 200.0, 150.0, 100.0, 50.0]

    def test_sort_unknown_order_keeps_result(self, search_data):
        ctrl = DatabasePluginController()
        rows = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_sort=True, sort_by="价格", sort_order="未知"
            )
        )
        assert len(rows) == 5

    def test_sort_ean13_asc_and_desc(self, search_data):
        ctrl = DatabasePluginController()
        asc = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_sort=True, sort_by="Ean13码", sort_order="升序"
            )
        )
        asc_ids = [int(row.Ean13码[:12]) for row in asc]
        assert asc_ids == sorted(asc_ids)
        assert len(asc) == 5
        desc = ctrl.get_basic_search_data(
            BasicSearchParameterDataclass(
                has_sort=True, sort_by="Ean13码", sort_order="降序"
            )
        )
        desc_ids = [int(row.Ean13码[:12]) for row in desc]
        assert desc_ids == sorted(desc_ids, reverse=True)


class TestAnalysisQueries:
    def test_inventory_summary_and_batch_wave_ranges(
        self, search_data, ean13_of
    ):
        ctrl = DatabasePluginController()
        groups, total = ctrl.get_inventory_summary_groups()
        assert total == 4
        assert [
            (row.品牌名称, row.产品名称, row.总件数, row.在库件数, row.已售件数)
            for row in groups
        ] == [
            ("NIKE", "T恤", 2, 1, 1),
            ("Adidas", "外套", 1, 0, 1),
            ("NIKE", "裤子", 1, 1, 0),
            ("adidas", "帽子", 1, 1, 0),
        ]
        paginated, paginated_total = ctrl.get_inventory_summary_groups(
            limit=1, offset=0
        )
        assert paginated_total == 4
        assert [(r.品牌名称, r.产品名称) for r in paginated] == [("NIKE", "T恤")]

        batch_rows, batch_total = ctrl.get_inventory_batch_ranges("NIKE", "T恤")
        assert batch_total == 1
        assert len(batch_rows) == 1
        row = batch_rows[0]
        assert isinstance(row, InventoryBatchSummaryDataclass)
        assert row.批次编号 == "202401001"
        assert row.起始EAN13 == ean13_of(search_data["inv1"].id)
        assert row.结束EAN13 == ean13_of(search_data["inv2"].id)
        assert (row.件数, row.在库件数, row.已售件数) == (2, 1, 1)

        wave_rows, wave_total = ctrl.get_inventory_wave_ranges("NIKE", "T恤")
        assert wave_total == 2
        assert all(isinstance(item, InventoryWaveSummaryDataclass) for item in wave_rows)
        assert [(r.波次编号, r.件数, r.在库件数, r.已售件数) for r in wave_rows] == [
            ("20240613001", 1, 0, 1),
            ("未出库", 1, 1, 0),
        ]

    def test_return_summary_ranges_and_expand_items(self, search_data, ean13_of):
        ctrl = DatabasePluginController()
        groups, total = ctrl.get_return_summary_groups()
        assert total == 3
        assert [
            (row.品牌名称, row.产品名称, row.退货件数, row.累计退货次数)
            for row in groups
        ] == [
            ("Adidas", "外套", 1, 2),
            ("NIKE", "T恤", 1, 1),
            ("adidas", "帽子", 1, 1),
        ]
        ranges, range_total = ctrl.get_return_ranges("Adidas", "外套")
        assert range_total == 1
        assert len(ranges) == 1
        range_row = ranges[0]
        assert range_row.批次编号 == "202401002"
        assert range_row.起始EAN13 == ean13_of(search_data["inv3"].id)
        assert range_row.结束EAN13 == ean13_of(search_data["inv3"].id)
        assert range_row.件数 == 1
        assert range_row.退货次数合计 == 2

        items = ctrl.get_range_detail_items(
            search_data["inv1"].id,
            search_data["inv2"].id,
            limit=10,
            offset=0,
        )
        assert [item.EAN13码 for item in items] == [
            ean13_of(search_data["inv1"].id),
            ean13_of(search_data["inv2"].id),
        ]
        assert [item.是否售出 for item in items] == [False, True]
        assert [item.退货次数 for item in items] == [0, 1]
        assert items[1].波次编号 == "20240613001"

        filtered_rows, filtered_total = ctrl.get_range_detail_page(
            search_data["inv1"].id,
            search_data["inv2"].id,
            limit=10,
            offset=0,
            ean13_filter=ean13_of(search_data["inv2"].id),
        )
        assert filtered_total == 1
        assert [item.EAN13码 for item in filtered_rows] == [
            ean13_of(search_data["inv2"].id)
        ]
        partial_rows, partial_total = ctrl.get_range_detail_page(
            search_data["inv1"].id,
            search_data["inv2"].id,
            limit=10,
            offset=0,
            ean13_filter=ean13_of(search_data["inv2"].id)[-4:],
        )
        assert partial_total >= 1
        assert ean13_of(search_data["inv2"].id) in [
            item.EAN13码 for item in partial_rows
        ]
        empty_rows, empty_total = ctrl.get_range_detail_page(
            search_data["inv1"].id,
            search_data["inv2"].id,
            limit=10,
            offset=0,
            ean13_filter="not-digits",
        )
        assert empty_rows == []
        assert empty_total == 0
