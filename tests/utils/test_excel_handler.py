"""ExcelHandler 导入导出测试。"""

from dataclasses import dataclass
from pathlib import Path

import openpyxl
import pytest

from src.utils.excel_handler import ExcelHandler


@dataclass
class SampleRow:
    name: str
    age: int
    active: bool


class TestExcelHandler:
    def test_initialize_without_errors(self):
        handler = ExcelHandler()
        assert isinstance(handler, ExcelHandler)
        assert handler.get_data() is None
        assert handler.get_header() is None
        assert handler.get_header_type() is None

    def test_set_dataclass_sets_header_and_types(self):
        handler = ExcelHandler()
        handler.set_dataclass(SampleRow)
        assert handler.get_header() == ["name", "age", "active"]
        assert handler.get_header_type() == {"name": str, "age": int, "active": bool}
        assert handler._current_dataclass is SampleRow

    def test_set_dataclass_invalid_dataclass_raises(self):
        handler = ExcelHandler()
        with pytest.raises(TypeError):
            handler.set_dataclass(str)

    def test_set_data_sets_variable(self):
        handler = ExcelHandler()
        data = [SampleRow("a", 1, True)]
        handler.set_data(data)
        assert handler.get_data() == data

    def test_export_and_read_roundtrip(self, tmp_path: Path):
        handler = ExcelHandler()
        handler.set_dataclass(SampleRow)
        rows = [SampleRow("张三", 18, True), SampleRow("李四", 20, False)]
        handler.set_data(rows)
        path = tmp_path / "output.xlsx"
        handler.export2excel(path)
        assert path.exists()

        wb = openpyxl.load_workbook(path)
        ws = wb.active
        values = list(ws.iter_rows(values_only=True))
        assert values == [
            ("name", "age", "active"),
            ("张三", 18, True),
            ("李四", 20, False),
        ]

        reader = ExcelHandler()
        reader.set_dataclass(SampleRow)
        reader.read_from_excel(path)
        assert reader.get_data() == rows
