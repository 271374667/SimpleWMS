"""数据 service 层测试：查询、写入、属性、退货与清空。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func

from src.common.database.entity import model
from src.common.database.service.add_model_service import AddModelService
from src.common.database.service.clear_service import ClearService
from src.common.database.service.get_attribute_service import GetAttributeService
from src.common.database.service.get_model_service import GetModelService
from src.common.database.service.set_model_service import SetModelService


class TestGetModelService:
    def test_queries(self, session, batch_factory, wave_factory, inventory_factory):
        batch = batch_factory("202401001")
        wave = wave_factory("20240101001")
        inv = inventory_factory(batch=batch, wave=wave)
        svc = GetModelService()
        assert svc.get_all_inventory().all() == [inv]
        assert svc.get_all_batch().all() == [batch]
        assert svc.get_all_wave().all() == [wave]
        assert svc.get_all_data().all() == [(inv, batch, wave)]
        assert svc.get_custom_query(func.count(model.Inventory.id)).scalar() == 1


class TestAddModelService:
    def test_add_inventory_reuses_existing_batch(self, session, batch_factory):
        batch = batch_factory("202401001")
        svc = AddModelService()
        new_batch = model.Batch(
            batch_serial_number="202401001", batch_name="另一个名字"
        )
        inv = svc.add_inventory("衣服", 10.5, "品牌", new_batch)
        assert inv.id is not None
        assert inv.batch_id == batch.id
        assert session.query(model.Batch).count() == 1

    def test_add_inventory_creates_new_batch_and_with_id(self, session):
        svc = AddModelService()
        new_batch = model.Batch(
            batch_serial_number="202402002", batch_name="2024年02月第002批"
        )
        inv = svc.add_inventory("衣服", 1.0, "品牌", new_batch, id=99, is_active=0)
        assert inv.id == 99
        assert inv.is_active == 0
        assert inv.batch.batch_serial_number == "202402002"
        assert session.query(model.Batch).count() == 1

    def test_add_one_record_with_and_without_wave(
        self, session, batch_factory, wave_factory
    ):
        svc = AddModelService()
        batch = batch_factory("202401001")
        wave = wave_factory("20240101001")
        inv1 = model.Inventory(item_name="a", price=1, brand="b")
        svc.add_one_record(inv1, batch)
        assert inv1.batch_id == batch.id
        assert inv1.wave is None

        inv2 = model.Inventory(item_name="c", price=2, brand="d")
        svc.add_one_record(inv2, batch, wave)
        assert inv2.wave_id == wave.id

    def test_add_many_records(self, session, batch_factory):
        svc = AddModelService()
        batch1 = batch_factory("202401001")
        batch2 = batch_factory("202401002")
        items = [
            model.Inventory(item_name="a", price=1, brand="b", batch=batch1),
            model.Inventory(item_name="c", price=2, brand="d", batch=batch2),
        ]
        svc.add_many_records(items)
        assert session.query(model.Inventory).count() == 2
        svc.add_many_records([])
        assert session.query(model.Inventory).count() == 2

    def test_add_batch_and_wave_with_and_without_id(self, session):
        svc = AddModelService()
        b1 = svc.add_batch("202401001", "名1", datetime(2024, 1, 1))
        assert b1.id is not None
        b2 = svc.add_batch("202401002", "名2", datetime(2024, 1, 2), id=50, is_active=0)
        assert b2.id == 50 and b2.is_active == 0
        w1 = svc.add_wave("20240101001", "波1", datetime(2024, 1, 1))
        assert w1.id is not None
        w2 = svc.add_wave(
            "20240101002", "波2", datetime(2024, 1, 2), id=60, is_active=0
        )
        assert w2.id == 60 and w2.is_active == 0


class TestGetAttributeService:
    def test_latest_ids_empty_and_non_empty(self, session, inventory_factory):
        svc = GetAttributeService()
        assert svc.get_batch_latest_id() == 0
        assert svc.get_wave_latest_id() == 0
        assert svc.get_inventory_latest_id() == 0
        inv = inventory_factory()
        batch_id = inv.batch_id
        assert svc.get_batch_latest_id() == batch_id
        assert svc.get_inventory_latest_id() == inv.id

    def test_month_serial_list_filters_old(self, session, batch_factory, wave_factory):
        now = datetime.now()
        batch_factory("202401001", created_time=now - timedelta(days=1))
        batch_factory("202201002", created_time=now - timedelta(days=400))
        wave_factory("20240101001", created_time=now - timedelta(days=1))
        wave_factory("20220101002", created_time=now - timedelta(days=400))
        svc = GetAttributeService()
        assert svc.get_all_batch_serial_number_this_month() == ["202401001"]
        assert svc.get_all_wave_serial_number_this_month() == ["20240101001"]

    def test_get_latest_batch_calculates_first_when_none_without_creating(
        self, session
    ):
        svc = GetAttributeService()
        serial = svc.get_latest_batch_serial_number()
        now = datetime.now()
        assert serial == f"{now.year}{now.month:02d}001"
        assert session.query(model.Batch).count() == 0

    def test_get_latest_batch_reuses_today(self, session, batch_factory):
        batch_factory("202401007", created_time=datetime.now())
        assert GetAttributeService().get_latest_batch_serial_number() == "202401007"
        assert session.query(model.Batch).count() == 1

    def test_get_latest_batch_calculates_next_when_latest_not_today(
        self, session, batch_factory
    ):
        batch_factory("202401007", created_time=datetime.now() - timedelta(days=2))
        serial = GetAttributeService().get_latest_batch_serial_number()
        now = datetime.now()
        assert serial == f"{now.year}{now.month:02d}008"
        # 只计算不落库
        assert session.query(model.Batch).count() == 1

    def test_get_latest_batch_compares_year_month_day(self, monkeypatch):
        from datetime import date

        import src.common.database.service.get_attribute_service as attr_mod

        class FakeDate(date):
            @classmethod
            def today(cls):
                return date(2026, 12, 15)

        monkeypatch.setattr(attr_mod, "date", FakeDate)
        # 跨年同月同日不能复用
        batch = model.Batch(
            batch_serial_number="202512007",
            batch_name="2025年12月第007批",
            created_time=datetime(2025, 12, 15, 10, 0, 0),
        )
        from src.common.database import Session

        Session.add(batch)
        Session.commit()
        svc = GetAttributeService()
        # 本月没有批次时按规则返回当月第 001 批
        assert svc.get_latest_batch_serial_number() == "202612001"
        # 本月已有批次后，即使最新一条是去年同月同日，也不复用旧批次号
        current = model.Batch(
            batch_serial_number="202612003",
            batch_name="2026年12月第003批",
            created_time=datetime(2026, 12, 1, 10, 0, 0),
        )
        Session.add(current)
        Session.commit()
        old_same_day = model.Batch(
            batch_serial_number="202512008",
            batch_name="2025年12月第008批",
            created_time=datetime(2025, 12, 15, 10, 0, 0),
        )
        Session.add(old_same_day)
        Session.commit()
        assert svc.get_latest_batch_serial_number() == "202612009"

    def test_get_latest_batch_raises_when_sequence_999(self, session, batch_factory):
        from src.common.database.utils.serial_number import (
            BatchSerialNumberLimitError,
        )

        batch_factory("202401999", created_time=datetime.now() - timedelta(days=2))
        with pytest.raises(BatchSerialNumberLimitError, match="999"):
            GetAttributeService().get_latest_batch_serial_number()

    def test_get_latest_wave_calculates_first_when_none_without_creating(self, session):
        svc = GetAttributeService()
        serial = svc.get_latest_wave_serial_number()
        now = datetime.now()
        assert serial == f"{now.year}{now.month:02d}{now.day:02d}001"
        assert session.query(model.Wave).count() == 0

    def test_get_latest_wave_reuses_today(self, session, wave_factory):
        wave_factory("20240101009", created_time=datetime.now())
        assert GetAttributeService().get_latest_wave_serial_number() == "20240101009"
        assert session.query(model.Wave).count() == 1

    def test_get_latest_wave_calculates_today_when_latest_old_without_creating(
        self, session, wave_factory
    ):
        wave_factory("20240101009", created_time=datetime.now() - timedelta(days=1))
        serial = GetAttributeService().get_latest_wave_serial_number()
        now = datetime.now()
        assert serial == f"{now.year}{now.month:02d}{now.day:02d}001"
        assert session.query(model.Wave).count() == 1

    def test_group_by_batch_brand_name_queries(
        self, session, batch_factory, inventory_factory
    ):
        batch = batch_factory("202401001")
        inventory_factory(item_name="衣", brand="牌", batch=batch, is_sold=0)
        inventory_factory(item_name="衣", brand="牌", batch=batch, is_sold=1)
        inventory_factory(
            item_name="裤", brand="牌", batch=batch, is_sold=1, return_times=2
        )
        svc = GetAttributeService()
        all_rows = svc.get_all_inventory_and_count_group_by_batch_brand_name()
        assert {row[0]: row[4] for row in all_rows} == {"衣": 2, "裤": 1}
        unsold = svc.get_unsold_inventory_and_count_group_by_batch_brand_name()
        assert {row[0]: row[4] for row in unsold} == {"衣": 1}
        sold = svc.get_sold_inventory_and_count_group_by_batch_brand_name()
        assert {row[0]: row[4] for row in sold} == {"衣": 1, "裤": 1}
        limited = svc.get_all_inventory_and_count_group_by_batch_brand_name(
            limit=1, offset=0
        )
        assert len(limited) == 1
        limited_unsold = svc.get_unsold_inventory_and_count_group_by_batch_brand_name(
            limit=1, offset=0
        )
        assert len(limited_unsold) == 1


class TestSetModelService:
    def test_set_wave_integer_ean13_and_new_wave(
        self, session, inventory_factory, wave_factory
    ):
        inv = inventory_factory(item_name="衣")
        wave = model.Wave(
            wave_serial_number="20240101001", wave_name="2024年01月01日第001波"
        )
        SetModelService().set_wave_for_inventory(inv.id, wave)
        session.refresh(inv)
        assert inv.is_sold == 1
        assert inv.wave is not None
        assert inv.wave.wave_serial_number == "20240101001"

    def test_set_wave_12_digit_string_and_existing_wave(
        self, session, inventory_factory, wave_factory
    ):
        inv = inventory_factory(item_name="衣")
        prefix = str(inv.id).zfill(12)
        existing = wave_factory("20240101002")
        wave = model.Wave(
            wave_serial_number="20240101002", wave_name="2024年01月01日第002波"
        )
        SetModelService().set_wave_for_inventory(prefix, wave)
        session.refresh(inv)
        assert inv.is_sold == 1
        assert inv.wave_id == existing.id
        assert session.query(model.Wave).count() == 1

    def test_set_wave_13_digit_string(self, session, inventory_factory, wave_factory):
        from src.common.database.utils.convert import EAN13Converter

        inv = inventory_factory(item_name="衣")
        wave = wave_factory("20240101003")
        SetModelService().set_wave_for_inventory(
            EAN13Converter.convert_id_to_ean13(inv.id), wave
        )
        session.refresh(inv)
        assert inv.wave_id == wave.id

    def test_set_wave_not_found_returns(self, session):
        SetModelService().set_wave_for_inventory(
            "0000000000017", model.Wave(wave_serial_number="20240101001", wave_name="x")
        )
        assert session.query(model.Inventory).count() == 0

    def test_set_wave_none_marks_return(self, session, inventory_factory, wave_factory):
        wave = wave_factory("20240101001")
        inv = inventory_factory(is_sold=1, return_times=1, wave=wave)
        SetModelService().set_wave_for_inventory(inv.id, None)
        assert inv.is_sold == 0
        assert inv.return_times == 2
        assert inv.wave is None
        assert inv.wave_id is None

    def test_set_inventory_return_and_sold(
        self, session, inventory_factory, wave_factory, ean13_of
    ):
        wave = wave_factory("20240101001")
        inv = inventory_factory(is_sold=1, return_times=2, wave=wave)
        SetModelService().set_inventory_return_and_sold(ean13_of(inv.id))
        session.refresh(inv)
        assert inv.is_sold == 0
        assert inv.return_times == 3
        assert inv.wave is None
        assert inv.wave_id is None
        # 找不到时只警告，不抛异常
        SetModelService().set_inventory_return_and_sold("0000000000999")

    def test_set_inventories_return_and_sold_commits_valid_batch(
        self, session, inventory_factory, wave_factory, ean13_of
    ):
        wave = wave_factory("20240101001")
        inv1 = inventory_factory(is_sold=1, return_times=1, wave=wave)
        inv2 = inventory_factory(is_sold=1, return_times=0, wave=wave)
        failures = SetModelService().set_inventories_return_and_sold(
            [ean13_of(inv1.id), ean13_of(inv2.id)]
        )
        assert failures == []
        session.refresh(inv1)
        session.refresh(inv2)
        assert inv1.is_sold == 0 and inv1.return_times == 2 and inv1.wave is None
        assert inv2.is_sold == 0 and inv2.return_times == 1 and inv2.wave is None

    def test_set_inventories_return_and_sold_rejects_whole_batch(
        self, session, inventory_factory, wave_factory, ean13_of
    ):
        wave = wave_factory("20240101001")
        valid = inventory_factory(
            item_name="可退衣", is_sold=1, return_times=1, wave=wave
        )
        valid2 = inventory_factory(
            item_name="可退裤", is_sold=1, return_times=0, wave=wave
        )
        unsold = inventory_factory(item_name="未出库鞋", is_sold=0, wave=None)
        duplicate = inventory_factory(item_name="重复帽", is_sold=1, wave=wave)
        missing_ean = ean13_of(9999)
        duplicate_ean = ean13_of(duplicate.id)
        failures = SetModelService().set_inventories_return_and_sold(
            [
                ean13_of(valid.id),
                ean13_of(valid2.id),
                ean13_of(unsold.id),
                missing_ean,
                duplicate_ean,
                duplicate_ean,
            ]
        )

        assert len(failures) == 4
        reasons = {failure.ean13: failure.reason for failure in failures}
        assert reasons[ean13_of(unsold.id)] == "商品未出库，无法退货"
        assert reasons[missing_ean] == "商品不存在"
        assert "重复" in reasons[duplicate_ean]
        unsold_failure = next(
            failure for failure in failures if failure.ean13 == ean13_of(unsold.id)
        )
        assert unsold_failure.item_name == "未出库鞋"

        # 任意一行失败时整批拒绝，所有商品都保持原状态
        session.expire_all()
        valid = session.get(model.Inventory, valid.id)
        valid2 = session.get(model.Inventory, valid2.id)
        unsold = session.get(model.Inventory, unsold.id)
        duplicate = session.get(model.Inventory, duplicate.id)
        assert (
            valid.is_sold == 1 and valid.return_times == 1 and valid.wave_id is not None
        )
        assert (
            valid2.is_sold == 1
            and valid2.return_times == 0
            and valid2.wave_id is not None
        )
        assert unsold.is_sold == 0 and unsold.wave_id is None
        assert duplicate.is_sold == 1 and duplicate.return_times == 0

    def test_set_inventories_return_and_sold_handles_invalid_and_empty(
        self, session, inventory_factory
    ):
        assert SetModelService().set_inventories_return_and_sold([]) == []
        inv = inventory_factory(is_sold=1)
        failures = SetModelService().set_inventories_return_and_sold(
            ["bad-ean", "00000000001X7"]
        )
        assert [failure.reason for failure in failures] == [
            "EAN13 格式无效",
            "EAN13 格式无效",
        ]
        session.refresh(inv)
        assert inv.is_sold == 1


class TestClearService:
    def test_clear_methods_and_clear_all(
        self, session, inventory_factory, wave_factory
    ):
        wave = wave_factory("20240101001")
        inventory_factory(wave=wave)
        svc = ClearService()
        svc.clear_all()
        assert session.query(model.Wave).count() == 0
        assert session.query(model.Batch).count() == 0
        assert session.query(model.Inventory).count() == 0
        # 单独调用各清理方法不报错
        inventory_factory()
        svc.clear_inventory()
        assert session.query(model.Inventory).count() == 0
        svc.clear_batch()
        svc.clear_wave()
