"""基于 Hypothesis 的核心纯逻辑属性测试。"""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from src.common.database.utils import serial_number
from src.common.database.utils.convert import (
    BatchConverter,
    EAN13Converter,
    WaveConverter,
)
from src.core.value_object import StorageVO

_SETTINGS = settings(max_examples=100, deadline=None)

_valid_names = st.text(min_size=1, max_size=16)
_positive_prices = st.floats(
    min_value=0.01,
    max_value=1_000_000_000.0,
    allow_nan=False,
    allow_infinity=False,
)
_valid_batch_serials = st.builds(
    lambda year, month, sequence: f"{year:04d}{month:02d}{sequence:03d}",
    st.integers(min_value=2000, max_value=2099),
    st.integers(min_value=1, max_value=12),
    st.integers(min_value=0, max_value=999),
)
_valid_wave_dates = st.dates(
    min_value=date(2000, 1, 1),
    max_value=date(2099, 12, 31),
)
_valid_wave_serials = st.builds(
    lambda day, sequence: (
        f"{day.year:04d}{day.month:02d}{day.day:02d}{sequence:03d}"
    ),
    _valid_wave_dates,
    st.integers(min_value=0, max_value=999),
)
_invalid_names = st.one_of(
    st.just(""),
    st.text(min_size=17, max_size=32),
)
_invalid_batch_serials = st.one_of(
    st.from_regex(r"[A-Za-z]{9}", fullmatch=True),
    st.from_regex(r"[0-9]{8}", fullmatch=True),
    st.from_regex(r"[0-9]{10}", fullmatch=True),
)
_invalid_prices = st.one_of(
    st.just(0.0),
    st.floats(max_value=0.0, allow_nan=False, allow_infinity=False),
)


class TestPropertyConversions:
    @_SETTINGS
    @given(_valid_batch_serials)
    def test_batch_serial_and_name_round_trip(self, serial: str) -> None:
        name = BatchConverter.convert_batch_serial_number_to_batch_name(serial)
        assert BatchConverter.convert_batch_name_to_batch_serial_number(name) == serial
        converted = BatchConverter.convert_batch_serial_number_to_datetime(serial)
        assert (converted.year, converted.month, converted.day) == (
            int(serial[:4]),
            int(serial[4:6]),
            1,
        )

    @_SETTINGS
    @given(_valid_wave_serials)
    def test_wave_serial_and_name_round_trip(self, serial: str) -> None:
        name = WaveConverter.convert_wave_serial_number_to_wave_name(serial)
        assert WaveConverter.convert_wave_name_to_wave_serial_number(name) == serial
        converted = WaveConverter.convert_wave_serial_number_to_datetime(serial).date()
        assert converted == date(
            int(serial[:4]), int(serial[4:6]), int(serial[6:8])
        )

    @_SETTINGS
    @given(st.integers(min_value=0, max_value=999_999_999_999))
    def test_ean13_id_round_trip_and_check_digit(self, item_id: int) -> None:
        ean13 = EAN13Converter.convert_id_to_ean13(item_id)
        assert len(ean13) == 13
        assert ean13.isdigit()
        assert EAN13Converter.convert_ean13_to_id(ean13) == item_id
        assert EAN13Converter.convert_length12str_to_ean13(ean13[:12]) == ean13

        digits = [int(char) for char in ean13]
        checksum = (
            10 - sum(digits[index] * (1 if index % 2 == 0 else 3) for index in range(12)) % 10
        ) % 10
        assert digits[12] == checksum

    @_SETTINGS
    @given(st.one_of(st.text(max_size=11), st.text(min_size=13, max_size=16)))
    def test_ean13_length12_invalid_length_raises(self, value: str) -> None:
        with pytest.raises(ValueError, match="length of the input must be 12"):
            EAN13Converter.convert_length12str_to_ean13(value)

    @_SETTINGS
    @given(st.one_of(st.text(max_size=12), st.text(min_size=14, max_size=17)))
    def test_ean13_to_length12_invalid_length_raises(self, value: str) -> None:
        with pytest.raises(ValueError, match="length of the input must be 13"):
            EAN13Converter.convert_ean13_to_length12str(value)


class TestPropertySerialNumber:
    @_SETTINGS
    @given(st.lists(_valid_batch_serials, max_size=20))
    def test_sort_batch_serials_descending(self, serials: list[str]) -> None:
        assert serial_number.sort_serial_number(serials) == sorted(
            serials, key=int, reverse=True
        )

    @_SETTINGS
    @given(_valid_wave_serials)
    def test_parser_returns_last_three_digits(self, serial: str) -> None:
        assert serial_number.parser_serial_number_to_int(serial) == int(serial[-3:])


class TestPropertyStorageVO:
    @_SETTINGS
    @given(_valid_names, _valid_names, _positive_prices, _valid_batch_serials)
    def test_valid_data_builds_vo(
        self,
        name: str,
        brand: str,
        price: float,
        batch_serial_number: str,
    ) -> None:
        vo = StorageVO(
            name=name,
            brand=brand,
            price=price,
            batch_serial_number=batch_serial_number,
        )
        assert vo.name == name
        assert vo.brand == brand
        assert vo.price == price
        assert vo.batch_serial_number == batch_serial_number

    @_SETTINGS
    @given(_invalid_names)
    def test_invalid_name_rejected(self, name: str) -> None:
        with pytest.raises(ValidationError):
            StorageVO(
                name=name,
                brand="品牌",
                price=1.0,
                batch_serial_number="202401001",
            )

    @_SETTINGS
    @given(_invalid_names)
    def test_invalid_brand_rejected(self, brand: str) -> None:
        with pytest.raises(ValidationError):
            StorageVO(
                name="商品",
                brand=brand,
                price=1.0,
                batch_serial_number="202401001",
            )

    @_SETTINGS
    @given(_invalid_prices)
    def test_invalid_price_rejected(self, price: float) -> None:
        with pytest.raises(ValidationError):
            StorageVO(
                name="商品",
                brand="品牌",
                price=price,
                batch_serial_number="202401001",
            )

    @_SETTINGS
    @given(_invalid_batch_serials)
    def test_invalid_batch_serial_number_rejected(self, batch_serial_number: str) -> None:
        with pytest.raises(ValidationError):
            StorageVO(
                name="商品",
                brand="品牌",
                price=1.0,
                batch_serial_number=batch_serial_number,
            )
