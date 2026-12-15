"""编码转换工具测试：批次、波次、EAN13。"""

from __future__ import annotations

from datetime import datetime

import pytest

from src.common.database.utils.convert import (
    BatchConverter,
    EAN13Converter,
    WaveConverter,
)


class TestBatchConverter:
    def test_serial_number_to_datetime_uses_first_day(self):
        assert BatchConverter.convert_batch_serial_number_to_datetime(
            "202401001"
        ) == datetime(2024, 1, 1)

    def test_serial_number_to_batch_name(self):
        assert (
            BatchConverter.convert_batch_serial_number_to_batch_name("202401001")
            == "2024年01月第001批"
        )

    def test_batch_name_to_serial_number(self):
        assert (
            BatchConverter.convert_batch_name_to_batch_serial_number(
                "2024年01月第040批"
            )
            == "202401040"
        )

    def test_batch_name_to_serial_number_invalid_raises(self):
        with pytest.raises(ValueError, match="not a valid batch name"):
            BatchConverter.convert_batch_name_to_batch_serial_number("非法批次名")

    def test_int_to_batch_serial_number_uses_current_month(self):
        now = datetime.today()
        assert (
            BatchConverter.convert_int_to_batch_serial_number(7)
            == f"{now.year}{now.month:02d}007"
        )

    def test_serial_number_to_int(self):
        assert BatchConverter.convert_batch_serial_number_to_int("202401123") == 123


class TestWaveConverter:
    def test_11_digit_serial_to_datetime(self):
        assert WaveConverter.convert_wave_serial_number_to_datetime(
            "20240115007"
        ) == datetime(2024, 1, 15)

    def test_9_digit_serial_to_datetime_defaults_day_one(self):
        assert WaveConverter.convert_wave_serial_number_to_datetime(
            "202401007"
        ) == datetime(2024, 1, 1)

    @pytest.mark.parametrize(
        ("serial", "expected"),
        [
            ("20240115007", "2024年01月15日第007波"),
            ("202401007", "2024年01月01日第007波"),
        ],
    )
    def test_serial_to_wave_name(self, serial, expected):
        assert WaveConverter.convert_wave_serial_number_to_wave_name(serial) == expected

    def test_wave_name_to_serial_number(self):
        assert (
            WaveConverter.convert_wave_name_to_wave_serial_number(
                "2024年01月15日第007波"
            )
            == "20240115007"
        )

    def test_wave_name_to_serial_number_invalid_raises(self):
        with pytest.raises(ValueError, match="not a valid wave name"):
            WaveConverter.convert_wave_name_to_wave_serial_number("非法波次名")

    def test_int_to_wave_serial_number_uses_current_date(self):
        now = datetime.today()
        assert (
            WaveConverter.convert_int_to_wave_serial_number(9)
            == f"{now.year}{now.month:02d}{now.day:02d}009"
        )

    def test_serial_number_to_int(self):
        assert WaveConverter.convert_wave_serial_number_to_int("20240115007") == 7


class TestEAN13Converter:
    def test_length12_to_ean13(self):
        assert (
            EAN13Converter.convert_length12str_to_ean13("000000000001")
            == "0000000000017"
        )

    def test_length12_to_ean13_invalid_length_raises(self):
        with pytest.raises(ValueError, match="length of the input must be 12"):
            EAN13Converter.convert_length12str_to_ean13("123")

    def test_ean13_to_length12(self):
        assert (
            EAN13Converter.convert_ean13_to_length12str("0000000000017")
            == "000000000001"
        )

    def test_ean13_to_length12_invalid_length_raises(self):
        with pytest.raises(ValueError, match="length of the input must be 13"):
            EAN13Converter.convert_ean13_to_length12str("123")

    def test_id_to_ean13(self):
        assert EAN13Converter.convert_id_to_ean13(1) == "0000000000017"
        assert EAN13Converter.convert_id_to_ean13(7) == "0000000000079"

    def test_ean13_to_id(self):
        assert EAN13Converter.convert_ean13_to_id("0000000000017") == 1
