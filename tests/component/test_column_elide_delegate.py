"""EAN13 列左侧省略委托测试。"""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStyleOptionViewItem

from src.component.mvc_table import MVCTable
from src.core.wms_dataclass import (
    BasicSearchDataclass,
    InventoryBatchSummaryDataclass,
)


class TestColumnElideDelegate:
    def test_ean13_columns_use_left_elide(self, qapp):
        table = MVCTable()
        table.set_dataclass(InventoryBatchSummaryDataclass)
        table.add_row(
            InventoryBatchSummaryDataclass(
                批次编号="202401001",
                入库日期=date(2024, 1, 10),
                起始EAN13="0000000000017",
                结束EAN13="0000000000031",
                件数=2,
                在库件数=2,
                已售件数=0,
            )
        )
        delegate = table.get_elide_delegate()
        assert delegate.get_elide_left_columns() == {2, 3}

        start_option = QStyleOptionViewItem()
        delegate.initStyleOption(start_option, table.get_model().index(0, 2))
        assert start_option.textElideMode == Qt.TextElideMode.ElideLeft

        end_option = QStyleOptionViewItem()
        delegate.initStyleOption(end_option, table.get_model().index(0, 3))
        assert end_option.textElideMode == Qt.TextElideMode.ElideLeft

        batch_option = QStyleOptionViewItem()
        delegate.initStyleOption(batch_option, table.get_model().index(0, 0))
        assert batch_option.textElideMode != Qt.TextElideMode.ElideLeft

        # 切换数据类后列索引重新映射，基础搜索的 Ean13码 同样左侧省略
        basic_table = MVCTable()
        basic_table.set_dataclass(BasicSearchDataclass)
        basic_table.add_row(
            BasicSearchDataclass(
                Ean13码="0000000000017",
                商品名称="衣",
                品牌名称="牌",
                价格=10.0,
                批次编号="202401001",
                入库时间=datetime(2024, 1, 10),
                入库天数=1,
                退货次数=0,
                是否售出=False,
            )
        )
        basic_delegate = basic_table.get_elide_delegate()
        assert basic_delegate.get_elide_left_columns() == {0}
        cell_option = QStyleOptionViewItem()
        basic_delegate.initStyleOption(
            cell_option, basic_table.get_model().index(0, 0)
        )
        assert cell_option.textElideMode == Qt.TextElideMode.ElideLeft
