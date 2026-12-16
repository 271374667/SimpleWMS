"""HomeController 主页统计口径测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from src.common.database.controller.home_controller import HomeController
from src.common.database.entity import model


@pytest.fixture
def card_number_data(batch_factory, wave_factory, inventory_factory):
    """近 30 天（10 天前）与超 30 天（40 天前）两套数据。"""
    now = datetime.now()
    recent_batch = batch_factory("202601101", created_time=now - timedelta(days=10))
    old_batch = batch_factory("202401102", created_time=now - timedelta(days=40))
    recent_wave = wave_factory("20260110101", created_time=now - timedelta(days=10))
    old_wave = wave_factory("20240101102", created_time=now - timedelta(days=40))
    inventory_factory(
        item_name="衣", brand="牌", price=10.0, batch=recent_batch, is_sold=0
    )
    inventory_factory(
        item_name="衣", brand="牌", price=20.0, batch=recent_batch, is_sold=0
    )
    inventory_factory(
        item_name="衣",
        brand="牌",
        price=30.0,
        batch=recent_batch,
        is_sold=1,
        wave=recent_wave,
    )
    inventory_factory(
        item_name="裤", brand="牌", price=40.0, batch=old_batch, is_sold=0
    )
    inventory_factory(
        item_name="裤",
        brand="牌",
        price=50.0,
        batch=old_batch,
        is_sold=1,
        wave=old_wave,
    )


@pytest.fixture
def flyout_data(batch_factory, wave_factory, inventory_factory):
    """构造自然月内/月前批次，以及月内/月前波次数据。"""
    today = datetime.now().date()
    month_begin = datetime(today.year, today.month, 1)
    before_month = month_begin - timedelta(days=1)
    b1 = batch_factory("202402001", created_time=month_begin + timedelta(minutes=1))
    b2 = batch_factory("202402002", created_time=month_begin)
    b_old = batch_factory("202402003", created_time=before_month)
    w1 = wave_factory("20240201001", created_time=month_begin + timedelta(minutes=1))
    w2 = wave_factory("20240201002", created_time=month_begin)
    w_old = wave_factory("20240201003", created_time=before_month)

    inventory_factory(item_name="A", brand="甲", price=10.0, batch=b1, is_sold=0)
    inventory_factory(item_name="A", brand="甲", price=20.0, batch=b1, is_sold=0)
    inventory_factory(
        item_name="S", brand="甲", price=30.0, batch=b1, is_sold=1, wave=w1
    )
    inventory_factory(item_name="B", brand="乙", price=40.0, batch=b2, is_sold=0)
    inventory_factory(
        item_name="S", brand="乙", price=50.0, batch=b2, is_sold=1, wave=w2
    )
    inventory_factory(item_name="O", brand="丙", price=60.0, batch=b_old, is_sold=0)
    inventory_factory(
        item_name="O", brand="丙", price=70.0, batch=b_old, is_sold=1, wave=w_old
    )
    return {
        "b1": b1,
        "b2": b2,
        "b_old": b_old,
        "w1": w1,
        "w2": w2,
        "w_old": w_old,
        "month_begin": month_begin,
    }


class TestHomeControllerCards:
    def test_numeric_cards(self, card_number_data):
        ctrl = HomeController()
        assert ctrl.get_current_item_quantity() == 2
        assert ctrl.get_current_money() == 30.0
        assert ctrl.get_current_storage() == 3
        assert ctrl.get_current_retrieval() == 1
        assert ctrl.get_all_batch_number() == 2
        assert ctrl.get_all_wave_number() == 2
        assert ctrl.get_all_item_quantity() == 5
        assert ctrl.get_all_money() == 150.0
        assert ctrl.get_all_storage() == 5
        assert ctrl.get_all_retrieval() == 2

    def test_current_batch_and_wave_names_preview_without_creating(self, session):
        ctrl = HomeController()
        now = datetime.now()
        batch_name = ctrl.get_current_batch_name()
        wave_name = ctrl.get_current_wave_name()
        assert batch_name == f"{now.year}年{now.month:02d}月第001批"
        assert wave_name == f"{now.year}年{now.month:02d}月{now.day:02d}日第001波"
        assert session.query(model.Batch).count() == 0
        assert session.query(model.Wave).count() == 0

    def test_current_batch_card_data(self, flyout_data):
        rows = HomeController().get_current_batch_card_data()
        assert [(r["batch_serial_number"], r["item_quantity"]) for r in rows] == [
            ("202402001", 2),
            ("202402002", 1),
        ]

    def test_all_batch_card_data(self, flyout_data):
        rows = HomeController().get_all_batch_card_data()
        assert [(r["batch_serial_number"], r["item_quantity"]) for r in rows] == [
            ("202402001", 3),
            ("202402002", 2),
            ("202402003", 2),
        ]

    def test_current_wave_card_data(self, flyout_data):
        rows = HomeController().get_current_wave_card_data()
        assert [(r["wave_serial_number"], r["item_quantity"]) for r in rows] == [
            ("20240201001", 1),
            ("20240201002", 1),
        ]

    def test_all_wave_card_data(self, flyout_data):
        rows = HomeController().get_all_wave_card_data()
        assert {r["wave_serial_number"]: r["item_quantity"] for r in rows} == {
            "20240201001": 1,
            "20240201002": 1,
            "20240201003": 1,
        }

    def test_current_item_quantity_card_data(self, flyout_data):
        rows = HomeController().get_current_item_quantity_card_data()
        assert [(r["name"], r["brand"], r["item_quantity"]) for r in rows] == [
            ("A", "甲", 2),
            ("B", "乙", 1),
        ]

    def test_all_item_quantity_card_data_includes_sold(self, flyout_data):
        rows = HomeController().get_all_item_quantity_card_data()
        mapping = {(r["name"], r["brand"]): r["item_quantity"] for r in rows}
        assert mapping == {
            ("A", "甲"): 2,
            ("S", "甲"): 1,
            ("B", "乙"): 1,
            ("S", "乙"): 1,
            ("O", "丙"): 2,
        }
        counts = [r["item_quantity"] for r in rows]
        assert counts == sorted(counts, reverse=True)

    def test_current_money_card_data(self, flyout_data):
        rows = HomeController().get_current_money_card_data()
        assert [(r["name"], r["price"]) for r in rows] == [("B", 40.0), ("A", 30.0)]

    def test_all_money_card_data(self, flyout_data):
        rows = HomeController().get_all_money_card_data()
        mapping = {(r["name"], r["brand"]): r["price"] for r in rows}
        assert mapping == {
            ("A", "甲"): 30.0,
            ("S", "甲"): 30.0,
            ("B", "乙"): 40.0,
            ("S", "乙"): 50.0,
            ("O", "丙"): 130.0,
        }
        prices = [r["price"] for r in rows]
        assert prices == sorted(prices, reverse=True)

    def test_current_storage_card_data(self, flyout_data):
        rows = HomeController().get_current_storage_card_data()
        assert [(r["name"], r["storage_number"]) for r in rows] == [
            ("A", 2),
            ("B", 1),
        ]

    def test_all_storage_card_data(self, flyout_data):
        rows = HomeController().get_all_storage_card_data()
        mapping = {(r["name"], r["brand"]): r["storage_number"] for r in rows}
        assert mapping == {("A", "甲"): 2, ("B", "乙"): 1, ("O", "丙"): 1}

    def test_current_retrieval_card_data(self, flyout_data):
        rows = HomeController().get_current_retrieval_card_data()
        mapping = {(r["name"], r["brand"]): r["retrieval_number"] for r in rows}
        assert mapping == {("S", "甲"): 1, ("S", "乙"): 1}

    def test_all_retrieval_card_data(self, flyout_data):
        rows = HomeController().get_all_retrieval_card_data()
        mapping = {(r["name"], r["brand"]): r["retrieval_number"] for r in rows}
        assert mapping == {("S", "甲"): 1, ("S", "乙"): 1, ("O", "丙"): 1}

    def test_empty_batch_and_wave_group_counts(
        self, batch_factory, wave_factory, inventory_factory
    ):
        now = datetime.now()
        empty_batch = batch_factory("202402010", created_time=now)
        used_batch = batch_factory("202402011", created_time=now)
        inventory_factory(item_name="衣", brand="牌", batch=used_batch)
        empty_wave = wave_factory("20240201001", created_time=now)
        used_wave = wave_factory("20240201002", created_time=now)
        inventory_factory(
            item_name="衣", brand="牌", batch=used_batch, wave=used_wave, is_sold=1
        )
        ctrl = HomeController()
        batch_rows = {
            r["batch_serial_number"]: r["item_quantity"]
            for r in ctrl.get_all_batch_card_data()
        }
        assert batch_rows[empty_batch.batch_serial_number] == 0
        assert batch_rows[used_batch.batch_serial_number] == 2
        wave_rows = {
            r["wave_serial_number"]: r["item_quantity"]
            for r in ctrl.get_all_wave_card_data()
        }
        assert wave_rows[empty_wave.wave_serial_number] == 0
        assert wave_rows[used_wave.wave_serial_number] == 1
