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
        calls: list[tuple[int, int]] = []

        def make_task(limit: int, offset: int):
            calls.append((limit, offset))

            def run() -> DataQueryOutcome:
                page_rows = items[offset : offset + limit]
                total_pages = max(1, (len(items) + limit - 1) // limit)
                return DataQueryOutcome(
                    rows=page_rows,
                    total_pages=total_pages,
                    total_count=len(items),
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
        assert calls == [(2, 0)]

        dialog.get_table().get_pagination_current_page_signal().emit(2)
        assert calls == [(2, 0), (2, 2)]
        assert len(dialog.get_table().get_data()) == 1
        assert dialog.get_table().get_data()[0].EAN13码 == "000000000003"
        assert dialog.get_page_info_label().text() == "共 3 件，第 2/2 页"

    def test_single_item_context_shows_single_ean13(self, qapp):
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
            lambda limit, offset: lambda: DataQueryOutcome(
                rows=[], total_pages=1, total_count=0
            ),
            per_page_count=10,
        )
        assert "0000000000017" in dialog.get_context_label().text()
        assert "~" not in dialog.get_context_label().text()
