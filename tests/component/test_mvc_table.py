"""MVC 表格组件测试（覆盖模型、视图与控制器）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest
from PySide6.QtCore import Qt

from src.component.mvc_table import MVCTable, MVCTableModel, MVCTableView


@dataclass
class SimpleData:
    column1: str
    column2: int


class TestMVCTableModel:
    def test_row_and_column_count_and_header(self, qapp):
        model = MVCTableModel()
        assert model.rowCount() == 0
        assert model.columnCount() == 0
        model.set_header(["column1", "column2"])
        assert model.columnCount() == 2
        assert model.headerData(0, Qt.Orientation.Horizontal) == "column1"
        assert model.headerData(0, Qt.Orientation.Vertical) is None
        assert (
            model.headerData(
                0, Qt.Orientation.Horizontal, role=Qt.ItemDataRole.EditRole
            )
            is None
        )

    def test_data_display_branches(self, qapp, mixed_rows):
        model = MVCTableModel(
            data=mixed_rows,
            headers=["text", "number", "day", "moment", "ratio"],
        )
        assert model.data(model.createIndex(0, 0)) == "bbb"
        assert model.data(model.createIndex(0, 1)) == "2"
        assert model.data(model.createIndex(0, 2)) == "2024-01-02"
        # datetime 是 date 的子类，实际按 date 分支显示
        assert model.data(model.createIndex(0, 3)) == "2024-01-02"
        assert model.data(model.createIndex(0, 4)) == 1.5
        assert model.data(model.createIndex(0, 0), Qt.ItemDataRole.EditRole) is None
        assert model.get_data() == mixed_rows

    def test_data_datetime_branch_when_date_is_shadowed(self, qapp, monkeypatch):
        import src.component.mvc_table as module

        @dataclass
        class DateTimeRow:
            moment: datetime

        class NotADate:
            pass

        monkeypatch.setattr(module, "date", NotADate)
        model = module.MVCTableModel(
            data=[DateTimeRow(datetime(2024, 1, 2, 1, 2, 3))],
            headers=["moment"],
        )
        assert model.data(model.createIndex(0, 0)) == "2024-01-02 01:02:03"

    def test_set_data_replaces_data(self, qapp):
        model = MVCTableModel()
        model.set_data([])
        assert model.get_data() == []

    def test_add_row_and_clear(self, qapp):
        model = MVCTableModel()
        model.add_row(SimpleData("data1", 1))
        assert model.rowCount() == 1
        assert model[0] == SimpleData("data1", 1)
        model.clear()
        assert model.rowCount() == 0

    def test_setitem_replaces_row(self, qapp):
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        model[0] = SimpleData("b", 2)
        assert model[0] == SimpleData("b", 2)

    def test_sort_str_int_date_datetime_and_other(self, qapp, mixed_rows):
        model = MVCTableModel(
            data=list(mixed_rows),
            headers=["text", "number", "day", "moment", "ratio"],
        )
        model.sort(1)
        assert [r.number for r in model.get_data()] == [1, 2, 3]
        model.sort(1, Qt.SortOrder.DescendingOrder)
        assert [r.number for r in model.get_data()] == [3, 2, 1]

        model.sort(0)
        assert [r.text for r in model.get_data()] == ["a", "aa", "bbb"]
        model.sort(0, Qt.SortOrder.DescendingOrder)
        assert [r.text for r in model.get_data()] == ["bbb", "aa", "a"]

        model.sort(2)
        assert [r.day.day for r in model.get_data()] == [1, 2, 3]
        model.sort(3)
        assert [r.moment.day for r in model.get_data()] == [1, 2, 3]
        model.sort(4)
        assert [r.ratio for r in model.get_data()] == [0.5, 1.5, 2.5]

    def test_sort_raises_for_unknown_field(self, qapp):
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["missing"])
        with pytest.raises(AttributeError):
            model.sort(0)


class TestMVCTableView:
    def test_set_header_without_model_is_noop(self, qapp):
        view = MVCTableView()
        view.set_header(["a", "b"])

    def test_set_model_set_header_and_sort_signal(self, qapp):
        view = MVCTableView()
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        view.set_model(model)
        view.set_header(["column1", "column2"])
        assert view.model() is model
        events = []
        view.columnSortChanged.connect(lambda name, order: events.append((name, order)))
        view.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        assert events == [("column2", Qt.SortOrder.DescendingOrder)]


class TestMVCTable:
    def test_facade_methods(self, qapp):
        table = MVCTable()
        assert table.get_view().model() is table.get_model()
        assert table.get_error_message_signal() is table.error_message
        assert table.get_sort_column_value() is None

        table.set_dataclass(SimpleData)
        assert table.get_model().columnCount() == 2

        table.add_row(SimpleData("a", 1))
        table.add_row(SimpleData("b", 2))
        assert table.get_data() == [SimpleData("a", 1), SimpleData("b", 2)]
        assert table.get_current_page_data() == table.get_data()
        assert table[0] == SimpleData("a", 1)
        table[0] = SimpleData("c", 3)
        assert table[0] == SimpleData("c", 3)

        table._column_sort_changed("column1", Qt.SortOrder.AscendingOrder)
        assert table.get_sort_column_value() == ("column1", Qt.SortOrder.AscendingOrder)

        table.set_data([SimpleData("x", 9)])
        assert table.get_data() == [SimpleData("x", 9)]
        table.clear()
        assert table.get_data() == []
