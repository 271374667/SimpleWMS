"""MVCTableWithPagination 组合组件测试。"""

from __future__ import annotations

from dataclasses import dataclass

from src.component.mvc_table_with_pagination import MVCTableWithPagination


@dataclass
class Row:
    name: str
    age: int


class TestMVCTableWithPagination:
    def test_all_facade_methods(self, qapp):
        widget = MVCTableWithPagination()
        widget.set_dataclass(Row)
        widget.add_row(Row("张三", 18))
        assert widget.get_data() == [Row("张三", 18)]
        assert widget.get_current_page_data() == [Row("张三", 18)]
        widget.set_data([Row("李四", 20)])
        assert widget.get_data() == [Row("李四", 20)]
        widget.clear()
        assert widget.get_data() == []

        assert widget.get_pagination_error_message_signal() is not None
        assert widget.get_pagination_current_page_signal() is not None
        assert widget.get_table_error_message_signal() is not None
        assert widget.get_table() is not None

        widget.set_total_pages(3)
        assert widget._pagination.get_total_pages() == 3
        widget.reset_sort()
        assert widget._table.get_sort_column_value() is None
