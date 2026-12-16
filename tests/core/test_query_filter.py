"""查询筛选器测试：时间、属性、ID、分组。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func

from src.common.database.entity import model
from src.common.database.query_filter import (
    AttrFilter,
    GroupByFilter,
    IdFilter,
    TimeFilter,
)
from src.core.enums import TimeFilterEnum


def _expected_month_offsets() -> set[int]:
    """按自然月口径计算 0/5/10/20/40 天前中落在本月的偏移集合。"""
    today = date.today()
    month_begin = today.replace(day=1)
    return {
        offset
        for offset in (0, 5, 10, 20, 40)
        if today - timedelta(days=offset) >= month_begin
    }


@pytest.fixture
def time_data(session, batch_factory, wave_factory, inventory_factory, fixed_times):
    """构造 0/5/10/20/40 天前五组批次、波次与库存。"""
    _, at = fixed_times
    result = []
    for offset in (0, 5, 10, 20, 40):
        batch = batch_factory(f"202401{offset + 1:03d}", created_time=at(offset))
        wave = wave_factory(f"20240101{offset + 1:03d}", created_time=at(offset))
        inv = inventory_factory(
            item_name=f"商品{offset}",
            brand="品牌A" if offset in (0, 10) else "品牌B",
            price=float(offset + 1),
            batch=batch,
            wave=wave,
        )
        result.append((offset, batch, wave, inv))
    return result


class TestGroupByFilter:
    def test_brand_and_brand_and_name_and_custom(self, session, time_data):
        q = session.query(model.Inventory.brand, func.count(1))
        grouped = GroupByFilter.brand(q).all()
        assert {row[0]: row[1] for row in grouped} == {"品牌A": 2, "品牌B": 3}

        q2 = session.query(
            model.Inventory.brand, model.Inventory.item_name, func.count(1)
        )
        grouped2 = GroupByFilter.brand_and_name(q2).all()
        assert len(grouped2) == 5

        q3 = session.query(model.Inventory.brand, func.count(1))
        grouped3 = GroupByFilter.custom_group_by(q3, model.Inventory.brand).all()
        assert len(grouped3) == 2


class TestIdFilter:
    def test_filters(self, session, time_data):
        first = time_data[0][3]
        second_batch = time_data[1][1]
        second_wave = time_data[1][2]
        from src.common.database.utils.convert import EAN13Converter

        ean = EAN13Converter.convert_id_to_ean13(first.id)
        assert (
            IdFilter.inventory_ean13(session.query(model.Inventory), ean).first().id
            == first.id
        )
        assert (
            IdFilter.inventory_id_greater_than(
                session.query(model.Inventory), first.id
            ).count()
            == 4
        )
        assert (
            IdFilter.batch_serial_number(
                session.query(model.Batch), second_batch.batch_serial_number
            ).first()
            is not None
        )
        assert (
            IdFilter.wave_serial_number(
                session.query(model.Wave), second_wave.wave_serial_number
            ).first()
            is not None
        )


class TestAttrFilter:
    def test_attr_filters(self, session, time_data):
        assert (
            AttrFilter.inventory_brand(session.query(model.Inventory), "品牌A").count()
            == 2
        )
        assert (
            AttrFilter.inventory_item_name(
                session.query(model.Inventory), "商品0"
            ).count()
            == 1
        )
        assert (
            AttrFilter.inventory_is_sold(session.query(model.Inventory), 0).count() == 5
        )
        batch_serial = time_data[0][1].batch_serial_number
        wave_serial = time_data[0][2].wave_serial_number
        assert (
            AttrFilter.batch_batch_serial_number(
                session.query(model.Batch), batch_serial
            ).count()
            == 1
        )
        assert (
            AttrFilter.wave_wave_serial_number(
                session.query(model.Wave), wave_serial
            ).count()
            == 1
        )


class TestTimeFilterInventory:
    @pytest.mark.parametrize(
        ("enum_value", "expected_offsets"),
        [
            (TimeFilterEnum.Today, {0}),
            (TimeFilterEnum.Week, {0, 5}),
            (TimeFilterEnum.FiftenDays, {0, 5, 10}),
            (TimeFilterEnum.Month, _expected_month_offsets()),
            (TimeFilterEnum.All, {0, 5, 10, 20, 40}),
        ],
    )
    def test_enum_filters(self, session, time_data, enum_value, expected_offsets):
        query = TimeFilter.inventory_created_time(
            session.query(model.Inventory), time_filter_enum=enum_value
        )
        got = {int(item.item_name.replace("商品", "")) for item in query.all()}
        assert got == expected_offsets

    def test_start_end_combinations(self, session, time_data, fixed_times):
        today, _ = fixed_times
        query = session.query(model.Inventory)
        assert TimeFilter.inventory_created_time(query).count() == 5
        start = today - timedelta(days=15)
        end = today - timedelta(days=7)

        only_start = TimeFilter.inventory_created_time(query, start_time=start)
        assert {i.item_name for i in only_start.all()} == {"商品0", "商品5", "商品10"}

        only_end = TimeFilter.inventory_created_time(query, end_time=end)
        assert {i.item_name for i in only_end.all()} == {"商品10", "商品20", "商品40"}

        both = TimeFilter.inventory_created_time(query, start_time=start, end_time=end)
        assert {i.item_name for i in both.all()} == {"商品10"}

    def test_invalid_enum_raises(self, session):
        with pytest.raises(ValueError, match="time_filter_enum"):
            TimeFilter.inventory_created_time(
                session.query(model.Inventory), time_filter_enum="invalid"
            )


class TestTimeFilterBatch:
    @pytest.mark.parametrize(
        ("enum_value", "expected_offsets"),
        [
            (TimeFilterEnum.Today, {0}),
            (TimeFilterEnum.Week, {0, 5}),
            (TimeFilterEnum.FiftenDays, {0, 5, 10}),
            (TimeFilterEnum.Month, _expected_month_offsets()),
            (TimeFilterEnum.All, {0, 5, 10, 20, 40}),
        ],
    )
    def test_enum_filters(self, session, time_data, enum_value, expected_offsets):
        query = TimeFilter.batch_created_time(
            session.query(model.Batch), time_filter_enum=enum_value
        )
        got = {int(batch.batch_serial_number[-3:]) - 1 for batch in query.all()}
        assert got == expected_offsets

    def test_start_end_combinations(self, session, time_data, fixed_times):
        today, _ = fixed_times
        query = session.query(model.Batch)
        assert TimeFilter.batch_created_time(query).count() == 5
        start = today - timedelta(days=15)
        end = today - timedelta(days=7)
        assert TimeFilter.batch_created_time(query, start_time=start).count() == 3
        assert TimeFilter.batch_created_time(query, end_time=end).count() == 3
        assert (
            TimeFilter.batch_created_time(query, start_time=start, end_time=end).count()
            == 1
        )

    def test_invalid_enum_raises(self, session):
        with pytest.raises(ValueError):
            TimeFilter.batch_created_time(
                session.query(model.Batch), time_filter_enum=123
            )

    def test_month_filter_uses_natural_month_boundary(
        self, session, batch_factory, monkeypatch
    ):
        from datetime import date, datetime

        import src.common.database.query_filter as query_filter_mod

        class FakeDate(date):
            @classmethod
            def today(cls):
                return date(2026, 12, 15)

        monkeypatch.setattr(query_filter_mod, "date", FakeDate)
        last_month = batch_factory(
            "202611001", created_time=datetime(2026, 11, 30, 23, 59, 59)
        )
        month_start = batch_factory(
            "202612001", created_time=datetime(2026, 12, 1, 0, 0, 0)
        )
        today_batch = batch_factory(
            "202612002", created_time=datetime(2026, 12, 15, 10, 0, 0)
        )
        result = TimeFilter.batch_created_time(
            session.query(model.Batch), time_filter_enum=TimeFilterEnum.Month
        ).all()
        assert {b.id for b in result} == {month_start.id, today_batch.id}
        assert last_month.id not in {b.id for b in result}


class TestTimeFilterWave:
    @pytest.mark.parametrize(
        ("enum_value", "expected_offsets"),
        [
            (TimeFilterEnum.Today, {0}),
            (TimeFilterEnum.Week, {0, 5}),
            (TimeFilterEnum.FiftenDays, {0, 5, 10}),
            (TimeFilterEnum.Month, _expected_month_offsets()),
            (TimeFilterEnum.All, {0, 5, 10, 20, 40}),
        ],
    )
    def test_enum_filters(self, session, time_data, enum_value, expected_offsets):
        query = TimeFilter.wave_created_time(
            session.query(model.Wave), time_filter_enum=enum_value
        )
        got = {int(wave.wave_serial_number[-3:]) - 1 for wave in query.all()}
        assert got == expected_offsets

    def test_start_end_combinations(self, session, time_data, fixed_times):
        today, _ = fixed_times
        query = session.query(model.Wave)
        assert TimeFilter.wave_created_time(query).count() == 5
        start = today - timedelta(days=15)
        end = today - timedelta(days=7)
        assert TimeFilter.wave_created_time(query, start_time=start).count() == 3
        assert TimeFilter.wave_created_time(query, end_time=end).count() == 3
        assert (
            TimeFilter.wave_created_time(query, start_time=start, end_time=end).count()
            == 1
        )

    def test_invalid_enum_raises(self, session):
        with pytest.raises(ValueError):
            TimeFilter.wave_created_time(
                session.query(model.Wave), time_filter_enum=object()
            )
