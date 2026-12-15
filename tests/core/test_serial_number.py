"""序列号工具测试。"""

from __future__ import annotations

from datetime import datetime

import pytest

from src.common.database.utils import serial_number


class TestSerialNumber:
    def test_sort_serial_number_empty_returns_same(self):
        items: list[str] = []
        assert serial_number.sort_serial_number(items) == []

    def test_sort_serial_number_11_digit_desc(self):
        data = ["20240101001", "20240101003", "20231231002"]
        assert serial_number.sort_serial_number(data) == [
            "20240101003",
            "20240101001",
            "20231231002",
        ]

    def test_sort_serial_number_9_digit_desc(self):
        data = ["202401001", "202401003", "202312002"]
        assert serial_number.sort_serial_number(data) == [
            "202401003",
            "202401001",
            "202312002",
        ]

    def test_gen_serial_number(self):
        now = datetime.today()
        assert serial_number.gen_serial_number(5) == f"{now.year}{now.month:02d}005"

    @pytest.mark.parametrize("value", ["202401001", "20240101001"])
    def test_parser_valid_lengths(self, value):
        assert serial_number.parser_serial_number_to_int(value) == 1

    @pytest.mark.parametrize("value", ["", "12345678", "1234567890", "123456789012"])
    def test_parser_invalid_length_raises(self, value):
        with pytest.raises(ValueError, match="序列号长度不正确"):
            serial_number.parser_serial_number_to_int(value)
