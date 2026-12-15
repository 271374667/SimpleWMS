"""RetrievalController 测试。"""

from __future__ import annotations

from datetime import datetime

from src.common.database.controller.retrieval_controller import (
    RetrievalController,
    RetrievalData,
)


class TestRetrievalController:
    def test_get_inventory_by_ean13_found_and_missing(
        self, inventory_factory, batch_factory, ean13_of
    ):
        batch = batch_factory("202401001", created_time=datetime(2024, 1, 2, 3, 4, 5))
        inv = inventory_factory(item_name="衣", brand="牌", price=12.0, batch=batch)
        ctrl = RetrievalController()
        data = ctrl.get_inventory_by_ean13(ean13_of(inv.id))
        assert isinstance(data, RetrievalData)
        assert data.name == "衣"
        assert data.brand == "牌"
        assert data.price == 12.0
        assert data.batch_name == "2024年01月第001批"
        assert data.storage_time == datetime(2024, 1, 2, 3, 4, 5)
        assert data.ean13 == ean13_of(inv.id)
        assert ctrl.get_inventory_by_ean13("0000000000999") is None

    def test_ean13_and_sold_helpers(self, inventory_factory, ean13_of):
        ctrl = RetrievalController()
        inv = inventory_factory(is_sold=0)
        ean = ean13_of(inv.id)
        assert ctrl.is_real_ean13(ean) is True
        assert ctrl.is_real_ean13("0000000000018") is False
        assert ctrl.is_inventory_sold(ean) is False
        assert ctrl.is_inventory_sold("0000000000999") is False
        inv.is_sold = 1
        from src.common.database import Session

        Session.commit()
        assert ctrl.is_inventory_sold(ean) is True

    def test_latest_wave_serial_and_wave_name(self):
        ctrl = RetrievalController()
        serial = ctrl.get_lastest_wave_serial_number()
        now = datetime.now()
        assert serial == f"{now.year}{now.month:02d}{now.day:02d}001"
        assert (
            ctrl.convert_wave_serial_number_to_wave_name("20240115007")
            == "2024年01月15日第007波"
        )

    def test_set_inventory_sold_existing_and_missing(
        self, session, inventory_factory, wave_factory, ean13_of
    ):
        ctrl = RetrievalController()
        inv = inventory_factory(item_name="衣")
        existing = wave_factory("20240101001")
        ctrl.set_inventory_sold(ean13_of(inv.id), "20240101001")
        session.refresh(inv)
        assert inv.is_sold == 1
        assert inv.wave_id == existing.id

        ctrl.set_inventory_sold("0000000000999", "20240101001")
