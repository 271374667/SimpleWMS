"""TableHandler 通用表格封装测试。"""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest
from qfluentwidgets.components import TableWidget

from src.core.dict_typing import StorageDict
from src.table_handler import TableHandler


@pytest.fixture
def table(qapp):
    widget = TableWidget()
    widget.setRowCount(20)
    widget.setColumnCount(4)
    return widget


@pytest.fixture
def handler(table):
    return TableHandler(table, StorageDict)


class TestTableHandler:
    def test_init_clears_and_keeps_headers(self, table, handler):
        assert handler.get_table() is table
        assert table.rowCount() == 20
        assert handler._headers == ["name", "brand", "price", "batch_serial_number"]

    def test_init_without_headers_then_set_headers(self, table):
        h = TableHandler(table)
        h.set_headers(StorageDict)
        assert h._headers == ["name", "brand", "price", "batch_serial_number"]
        h.set_headers(None)
        assert h._headers == ["name", "brand", "price", "batch_serial_number"]

    def test_add_row_and_get_data(self, handler):
        handler.add_row(
            {
                "name": "衣服",
                "brand": "品牌",
                "price": 12.5,
                "batch_serial_number": "202401001",
            }
        )
        data = handler.get_data()
        assert data == [
            {
                "name": "衣服",
                "brand": "品牌",
                "price": "12.5",
                "batch_serial_number": "202401001",
            }
        ]

    def test_add_row_length_mismatch_raises(self, handler):
        with pytest.raises(ValueError, match="数据长度和表头长度不一致"):
            handler.add_row({"name": "只给一个字段"})

    def test_add_row_returns_none_for_falsy_or_non_dict(self, handler):
        assert handler.add_row(("a", "b", "c", "d")) is None  # 类型非 dict 但长度一致
        empty = TableHandler(TableWidget())
        empty.set_headers(type("EmptyDict", (), {"__annotations__": {}}))
        assert empty.add_row({}) is None

    def test_add_rows_expands_rows_and_skips_empty(self, handler, table):
        rows = [
            {
                "name": f"衣{i}",
                "brand": "牌",
                "price": i,
                "batch_serial_number": "202401001",
            }
            for i in range(25)
        ]
        handler.add_rows(rows)
        assert table.rowCount() >= 20 + 25
        assert len(handler.get_data()) == 25
        assert handler.add_rows([]) is None
        assert handler.add_rows(("bad",)) is None

    def test_add_row_expands_when_table_is_full(self, handler, table):
        row = {
            "name": "衣",
            "brand": "牌",
            "price": 1,
            "batch_serial_number": "202401001",
        }
        for _ in range(20):
            handler.add_row(dict(row))
        assert table.rowCount() == 21
        assert len(handler.get_data()) == 20

    def test_add_rows_within_capacity_does_not_expand(self, handler, table):
        rows = [
            {
                "name": "衣",
                "brand": "牌",
                "price": 1,
                "batch_serial_number": "202401001",
            }
            for _ in range(3)
        ]
        before = table.rowCount()
        handler.add_rows(rows)
        assert table.rowCount() == before

    def test_set_data_clears_previous(self, handler, table):
        handler.add_row(
            {
                "name": "旧",
                "brand": "牌",
                "price": 1,
                "batch_serial_number": "202401001",
            }
        )
        handler.set_data(
            [
                {
                    "name": "新",
                    "brand": "牌",
                    "price": 2,
                    "batch_serial_number": "202401002",
                }
            ]
        )
        assert len(handler.get_data()) == 1
        assert handler.get_data()[0]["name"] == "新"

    def test_get_data_skips_partial_null_row(self, handler, table):
        handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1,
                "batch_serial_number": "202401001",
            }
        )
        table.setItem(1, 0, table.item(0, 0).clone())
        assert len(handler.get_data()) == 1

    def test_export_data_writes_excel(self, handler, tmp_path: Path):
        handler.set_show_headers(["名称", "品牌", "价格", "批次号"])
        handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1,
                "batch_serial_number": "202401001",
            }
        )
        path = tmp_path / "table.xlsx"
        handler.export_data(path)
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        assert rows[0] == ("名称", "品牌", "价格", "批次号")
        assert rows[1] == ("衣", "牌", "1", "202401001")

    def test_set_show_headers_updates_columns(self, handler, table):
        handler.set_show_headers(["名称", "品牌", "价格", "批次号"])
        assert table.columnCount() == 4
        assert handler.show_headers == ["名称", "品牌", "价格", "批次号"]
        # 相同列数再次设置覆盖条件另一分支
        handler.set_show_headers(["甲", "乙", "丙", "丁"])
        assert table.horizontalHeaderItem(0).text() == "甲"

    def test_scroll_to_and_get_last_row_index(self, handler, table):
        handler.add_row(
            {
                "name": "衣",
                "brand": "牌",
                "price": 1,
                "batch_serial_number": "202401001",
            }
        )
        assert handler.get_last_row_index() == 1
        handler.scroll_to_row(0)

    def test_get_last_row_index_when_first_row_empty(self, handler):
        assert handler.get_last_row_index() == 0

    def test_get_last_row_index_when_all_but_last_filled(self, handler, table):
        for row in range(19):
            for col, value in enumerate(["n", "b", "1", "202401001"]):
                from PySide6.QtWidgets import QTableWidgetItem

                table.setItem(row, col, QTableWidgetItem(value))
        assert handler.get_last_row_index() == 19

    def test_is_null_branches_and_signal(self, handler, table):
        from PySide6.QtWidgets import QTableWidgetItem

        emitted = []
        handler.null_skip_signal.connect(lambda r, c: emitted.append((r, c)))
        # 整行为空 -> True
        assert handler.is_null(0) is True
        # 指定列缺失 -> True
        assert handler.is_null(0, 2) is True
        # 填满一行 -> False
        for col, value in enumerate(["n", "b", "1", "202401001"]):
            table.setItem(0, col, QTableWidgetItem(value))
        assert handler.is_null(0) is False
        assert handler.is_null(0, 1) is False
        assert emitted
        # 回归：信号参数必须始终是 int 列索引，不能是 None（否则 Shiboken 报 NoneType 错误）
        assert all(isinstance(r, int) and isinstance(c, int) for r, c in emitted)
        assert (0, 0) in emitted

    def test_get_header_index_unknown_returns_none(self, handler):
        assert handler._get_header_index("不存在") is None
