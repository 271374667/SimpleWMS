"""Ean13RangeDialog 区间展开明细弹窗测试。"""

from __future__ import annotations

from datetime import date

from src.common.plugins.plugin_base import DataQueryOutcome, RangeSelection
from src.core.wms_dataclass import Ean13RangeItemDataclass
from src.view.ean13_range_dialog import Ean13RangeDialog


class TestEan13RangeDialog:
    def test_context_page_info_and_pagination(self, qapp):
        items = [
            Ean13RangeItemDataclass(
                EAN13码=f"00000000000{index}",
                产品名称="T恤",
                品牌名称="A",
                批次编号="202401001",
                波次编号="",
                入库日期=date(2024, 1, 10),
                是否售出=False,
                退货次数=0,
                价格=10.0,
            )
            for index in range(1, 4)
        ]
        calls: list[tuple[int, int, str]] = []

        def make_task(limit: int, offset: int, ean13_filter: str):
            calls.append((limit, offset, ean13_filter))

            def run() -> DataQueryOutcome:
                filtered = [
                    item for item in items if ean13_filter in item.EAN13码
                ]
                page_rows = filtered[offset : offset + limit]
                total_pages = max(1, (len(filtered) + limit - 1) // limit)
                return DataQueryOutcome(
                    rows=page_rows,
                    total_pages=total_pages,
                    total_count=len(filtered),
                )

            return run

        selection = RangeSelection(
            start_id=1,
            end_id=3,
            count=3,
            start_ean13="0000000000017",
            end_ean13="0000000000031",
            title="A / T恤 · 批次 202401001",
        )
        dialog = Ean13RangeDialog(selection, make_task, per_page_count=2)
        assert "共 3 件" in dialog.get_context_label().text()
        assert "0000000000017 ~ 0000000000031" in dialog.get_context_label().text()
        assert dialog.get_page_info_label().text() == "共 3 件，第 1/2 页"
        assert len(dialog.get_table().get_data()) == 2
        assert calls == [(2, 0, "")]

        dialog.get_table().get_pagination_current_page_signal().emit(2)
        assert calls == [(2, 0, ""), (2, 2, "")]
        assert len(dialog.get_table().get_data()) == 1
        assert dialog.get_table().get_data()[0].EAN13码 == "000000000003"
        assert dialog.get_page_info_label().text() == "共 3 件，第 2/2 页"

    def test_ean13_filter_resets_page_and_filters_rows(self, qapp):
        codes = [
            "1000000000017",
            "1000000000018",
            "1000000000020",
            "2000000000010",
        ]
        items = [
            Ean13RangeItemDataclass(
                EAN13码=code,
                产品名称="T恤",
                品牌名称="A",
                批次编号="202401001",
                波次编号="",
                入库日期=date(2024, 1, 10),
                是否售出=False,
                退货次数=0,
                价格=10.0,
            )
            for code in codes
        ]
        calls: list[tuple[int, int, str]] = []

        def make_task(limit: int, offset: int, ean13_filter: str):
            calls.append((limit, offset, ean13_filter))

            def run() -> DataQueryOutcome:
                filtered = [
                    item for item in items if ean13_filter in item.EAN13码
                ]
                total_pages = max(1, (len(filtered) + limit - 1) // limit)
                return DataQueryOutcome(
                    rows=filtered[offset : offset + limit],
                    total_pages=total_pages,
                    total_count=len(filtered),
                )

            return run

        selection = RangeSelection(
            start_id=1,
            end_id=4,
            count=4,
            start_ean13=codes[0],
            end_ean13=codes[-1],
            title="A / T恤",
        )
        dialog = Ean13RangeDialog(selection, make_task, per_page_count=2)
        assert dialog.get_page_info_label().text() == "共 4 件，第 1/2 页"
        dialog.get_table().get_pagination_current_page_signal().emit(2)
        assert dialog.get_page_info_label().text() == "共 4 件，第 2/2 页"

        # 输入过滤文本后回到第 1 页，只显示匹配区间内的商品
        dialog.get_filter_edit().setText("100000000001")
        assert calls[-1] == (2, 0, "100000000001")
        assert [row.EAN13码 for row in dialog.get_table().get_data()] == [
            codes[0],
            codes[1],
        ]
        assert dialog.get_page_info_label().text() == "共 2 件，第 1/1 页"

        dialog.get_filter_edit().setText("0020")
        assert [row.EAN13码 for row in dialog.get_table().get_data()] == [codes[2]]
        assert dialog.get_page_info_label().text() == "共 1 件，第 1/1 页"

        # 清空过滤恢复完整列表
        dialog.get_filter_edit().clear()
        assert dialog.get_page_info_label().text() == "共 4 件，第 1/2 页"
        assert len(dialog.get_table().get_data()) == 2

    def test_single_item_context_and_layout_margins(self, qapp):
        selection = RangeSelection(
            start_id=1,
            end_id=1,
            count=1,
            start_ean13="0000000000017",
            end_ean13="0000000000017",
            title="A / T恤",
        )
        dialog = Ean13RangeDialog(
            selection,
            lambda limit, offset, ean13_filter: lambda: DataQueryOutcome(
                rows=[], total_pages=1, total_count=0
            ),
            per_page_count=10,
        )
        assert "0000000000017" in dialog.get_context_label().text()
        assert "~" not in dialog.get_context_label().text()
        margins = dialog.layout().contentsMargins()
        assert (margins.left(), margins.right(), margins.top(), margins.bottom()) == (
            16,
            16,
            16,
            16,
        )
        table_margins = dialog.get_table().layout().contentsMargins()
        assert table_margins.left() == 0
        assert table_margins.right() == 0
        inner_margins = dialog.get_table()._table.layout().contentsMargins()
        assert inner_margins.left() == 0
        assert inner_margins.right() == 0
