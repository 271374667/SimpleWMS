"""StorageController 测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

from src.common.database.controller.storage_controller import (
    StorageController,
    StorageData,
)
from src.common.database.entity import model


class TestStorageController:
    def test_get_inventory_by_ean13_found_and_missing(
        self, inventory_factory, ean13_of
    ):
        inv = inventory_factory(item_name="衣")
        ctrl = StorageController()
        found = ctrl.get_inventory_by_ean13(ean13_of(inv.id))
        assert found is not None and found.id == inv.id
        assert ctrl.get_inventory_by_ean13("0000000000999") is None

    def test_export_to_database_new_and_existing_batches(self, session):
        ctrl = StorageController()
        ctrl.export_to_database(
            [("衣", "牌", 10.5, "202401001"), ("裤", "牌", 20, "202401001")]
        )
        assert session.query(model.Batch).count() == 1
        assert session.query(model.Inventory).count() == 2
        batch = session.query(model.Batch).one()
        assert batch.batch_serial_number == "202401001"
        items = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert items[0].item_name == "衣" and items[0].price == 10.5
        assert items[1].item_name == "裤" and items[1].batch_id == batch.id

    def test_latest_batch_and_inventory_ids(
        self, session, batch_factory, inventory_factory
    ):
        ctrl = StorageController()
        assert ctrl.get_latest_batch_serial_number() == (
            f"{datetime.now().year}{datetime.now().month:02d}001"
        )
        assert ctrl.get_latest_inventory_id() >= 0
        inv = inventory_factory(batch=session.query(model.Batch).first())
        assert ctrl.get_latest_inventory_id() == inv.id

    def test_get_all_inventory_and_batch_greater_than_id(
        self, inventory_factory, batch_factory
    ):
        from datetime import datetime as dt

        batch = batch_factory("202401001", created_time=dt(2024, 1, 1, 12, 0, 0))
        inv1 = inventory_factory(item_name="衣", brand="牌", price=1.0, batch=batch)
        inv2 = inventory_factory(item_name="裤", brand="牌", price=2.0, batch=batch)
        ctrl = StorageController()
        result = ctrl.get_all_inventory_and_batch_greater_than_id(inv1.id)
        assert [r.item_id for r in result] == [inv2.id]
        assert isinstance(result[0], StorageData)
        assert result[0].item_name == "裤"
        assert result[0].batch_name == "2024年01月第001批"
        assert result[0].created_time == dt(2024, 1, 1, 12, 0, 0)

    def test_ean13_and_sold_helpers(self, inventory_factory, wave_factory, ean13_of):
        ctrl = StorageController()
        inv = inventory_factory(is_sold=0)
        ean = ean13_of(inv.id)
        assert ctrl.is_real_ean13(ean) is True
        assert ctrl.is_real_ean13("0000000000018") is False
        assert ctrl.is_inventory_sold(ean) is False
        assert ctrl.is_inventory_sold("0000000000999") is False
        wave = wave_factory("20240101001")
        inv.is_sold = 1
        inv.wave = wave
        inv.wave_id = wave.id
        inv.batch = inv.batch
        from src.common.database import Session

        Session.commit()
        assert ctrl.is_inventory_sold(ean) is True

    def test_set_inventory_return_times_and_is_sold(
        self, inventory_factory, wave_factory, ean13_of, session
    ):
        wave = wave_factory("20240101001")
        inv = inventory_factory(is_sold=1, return_times=1, wave=wave)
        StorageController().set_inventory_return_times_and_is_sold(ean13_of(inv.id))
        session.refresh(inv)
        assert inv.is_sold == 0 and inv.return_times == 2 and inv.wave is None

    def test_is_batch_today_branches(self, batch_factory):
        ctrl = StorageController()
        assert ctrl._is_batch_today("202401001") is True  # 不存在返回 True
        batch_factory("202401002", created_time=datetime.now())
        assert ctrl._is_batch_today("202401002") is True
        batch_factory("202401003", created_time=datetime.now() - timedelta(days=2))
        assert ctrl._is_batch_today("202401003") is False
