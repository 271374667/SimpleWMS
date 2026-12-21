"""MVC 表格组件测试（覆盖模型、视图与控制器）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest
from PySide6.QtCore import QEvent, QModelIndex, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QApplication, QHeaderView

from src.component.mvc_table import MVCTable, MVCTableModel, MVCTableView
from src.component.table_behavior import TableBehavior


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
        assert model.data(model.createIndex(0, 0), Qt.ItemDataRole.EditRole) == "bbb"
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

    def test_flags_editable_and_invalid_index(self, qapp):
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        flags = model.flags(model.index(0, 0))
        assert flags & Qt.ItemFlag.ItemIsEditable
        assert model.flags(QModelIndex()) == Qt.ItemFlag.NoItemFlags

    def test_set_data_rejects_change_and_keeps_value(self, qapp):
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        rejected: list[bool] = []
        model.edit_rejected.connect(lambda: rejected.append(True))
        index = model.index(0, 0)
        assert model.setData(index, "b") is False
        assert model.data(index) == "a"
        assert rejected == [True]
        # 提交相同文本不算修改，不触发报错
        assert model.setData(index, "a") is True
        assert rejected == [True]
        # 非编辑角色与无效索引直接拒绝且不报错
        assert model.setData(index, "b", Qt.ItemDataRole.DisplayRole) is False
        assert model.setData(QModelIndex(), "b") is False
        assert rejected == [True]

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

    def test_header_free_resize_cell_selection_and_edit_triggers(self, qapp):
        view = MVCTableView()
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        view.set_model(model)
        header = view.horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert header.stretchLastSection() is False
        assert header.minimumSectionSize() == TableBehavior.MIN_SECTION_WIDTH
        # 任何列都不能被压缩到最小宽度以下，避免彻底隐藏后无法找回
        header.resizeSection(0, 1)
        assert header.sectionSize(0) == TableBehavior.MIN_SECTION_WIDTH
        header.resizeSection(1, 1)
        assert header.sectionSize(1) == TableBehavior.MIN_SECTION_WIDTH
        assert header.sectionSize(0) >= TableBehavior.MIN_SECTION_WIDTH
        assert sum(header.sectionSize(i) for i in range(2)) == header.width()
        assert (
            view.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectItems
        )
        triggers = view.editTriggers()
        assert triggers & QAbstractItemView.EditTrigger.DoubleClicked
        assert triggers & QAbstractItemView.EditTrigger.SelectedClicked
        assert triggers & QAbstractItemView.EditTrigger.EditKeyPressed
        assert triggers & QAbstractItemView.EditTrigger.AnyKeyPressed

    def test_header_equal_distribution_and_last_column_fills(self, qapp):
        view = MVCTableView()
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        view.set_model(model)
        view.resize(800, 200)
        view.show()
        for _ in range(3):
            qapp.processEvents()
        header = view.horizontalHeader()
        widths = [header.sectionSize(i) for i in range(2)]
        assert sum(widths) == header.width()
        assert abs(widths[0] - widths[1]) <= 1

        # 用户拖拽后保留自定义列宽，末列继续填充剩余空间
        header.resizeSection(0, 200)
        qapp.processEvents()
        view.resize(900, 200)
        for _ in range(3):
            qapp.processEvents()
        widths = [header.sectionSize(i) for i in range(2)]
        assert widths[0] == 200
        assert sum(widths) == header.width()
        view.close()

    def test_header_drag_keeps_all_columns_visible(self, qapp):
        view = MVCTableView()
        model = MVCTableModel(
            data=[SimpleData("a", 1)],
            headers=["column1", "column2", "column1", "column2"],
        )
        view.set_model(model)
        view.resize(700, 200)
        view.show()
        for _ in range(3):
            qapp.processEvents()
        header = view.horizontalHeader()

        def _sizes() -> list[int]:
            return [header.sectionSize(i) for i in range(header.count())]

        assert sum(_sizes()) == header.width()

        # 拖动第 1 列边界大幅向右放大，其他列应压缩但保留最小宽度且不出现横向滚动
        start_x = header.sectionViewportPosition(0) + header.sectionSize(0)
        pos = QPointF(start_x, 5)
        QApplication.sendEvent(
            header.viewport(),
            QMouseEvent(
                QEvent.Type.MouseButtonPress,
                pos,
                pos,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        move_pos = QPointF(start_x + 1000, 5)
        QApplication.sendEvent(
            header.viewport(),
            QMouseEvent(
                QEvent.Type.MouseMove,
                move_pos,
                move_pos,
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        QApplication.sendEvent(
            header.viewport(),
            QMouseEvent(
                QEvent.Type.MouseButtonRelease,
                move_pos,
                move_pos,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        for _ in range(3):
            qapp.processEvents()
        sizes = _sizes()
        assert all(size >= TableBehavior.MIN_SECTION_WIDTH for size in sizes)
        assert sum(sizes) == header.width()
        assert header.length() <= header.width()
        assert view.horizontalScrollBar().maximum() == 0

        # 窗口变窄时所有列重新适配，仍然全部在视窗内且不低于最小宽度
        view.resize(450, 200)
        for _ in range(3):
            qapp.processEvents()
        sizes = _sizes()
        assert all(size >= TableBehavior.MIN_SECTION_WIDTH for size in sizes)
        assert sum(sizes) == header.width()
        assert header.length() <= header.width()
        view.close()

    def test_copy_current_cell_to_clipboard(self, qapp):
        view = MVCTableView()
        model = MVCTableModel(
            data=[SimpleData("a", 1), SimpleData("b", 2)],
            headers=["column1", "column2"],
        )
        view.set_model(model)
        assert view.copy_current_cell() is False
        view.setCurrentIndex(model.index(0, 1))
        assert view.copy_current_cell() is True
        assert QApplication.clipboard().text() == "1"
        QTest.keyClick(
            view,
            Qt.Key.Key_C,
            Qt.KeyboardModifier.ControlModifier,
        )
        assert QApplication.clipboard().text() == "1"

    def test_editor_modification_restores_original_value(self, qapp):
        from qfluentwidgets.components import LineEdit

        view = MVCTableView()
        model = MVCTableModel(data=[SimpleData("a", 1)], headers=["column1", "column2"])
        view.set_model(model)
        view.resize(400, 300)
        view.show()
        qapp.processEvents()
        rejected: list[bool] = []
        model.edit_rejected.connect(lambda: rejected.append(True))
        index = model.index(0, 0)
        view.edit(index)
        qapp.processEvents()
        editor = view.findChild(LineEdit)
        assert editor is not None
        editor.setText("changed")
        QTest.keyClick(editor, Qt.Key.Key_Return)
        qapp.processEvents()
        assert model.data(index) == "a"
        assert rejected == [True]
        view.close()


class TestMVCTable:
    def test_facade_methods(self, qapp):
        table = MVCTable()
        assert table.get_view().model() is table.get_model()
        assert table.get_error_message_signal() is table.error_message
        assert table.get_edit_rejected_signal() is table.get_model().edit_rejected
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

    def test_reset_sort_clears_state_and_indicator(self, qapp):
        table = MVCTable()
        table.set_dataclass(SimpleData)
        table._column_sort_changed("column0", Qt.SortOrder.DescendingOrder)
        assert table.get_sort_column_value() == (
            "column0",
            Qt.SortOrder.DescendingOrder,
        )
        table.reset_sort()
        assert table.get_sort_column_value() is None
        assert table.get_view().horizontalHeader().sortIndicatorSection() == -1
