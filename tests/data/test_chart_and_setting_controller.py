"""ChartPluginController 与 SettingController 测试。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from src.common.database.controller.chart_plugin_controller import ChartPluginController
from src.common.database.controller.setting_controller import SettingController
from src.common.database.entity import model
from src.core.enums import TimeFilterEnum


class TestChartPluginController:
    def test_groupby_brand_filters(self, batch_factory, inventory_factory):
        now = datetime.now()
        old = now - timedelta(days=40)
        b1 = batch_factory("202401001", created_time=now)
        b2 = batch_factory("202401002", created_time=old)
        inventory_factory(item_name="a", brand="品牌A", batch=b1, is_sold=0)
        inventory_factory(item_name="b", brand="品牌A", batch=b1, is_sold=0)
        inventory_factory(item_name="c", brand="品牌B", batch=b1, is_sold=1)
        inventory_factory(item_name="d", brand="品牌C", batch=b2, is_sold=0)
        inventory_factory(item_name="e", brand="品牌C", batch=b2, is_sold=1)
        ctrl = ChartPluginController()

        all_unsold = dict(ctrl.get_count_groupby_brand())
        assert all_unsold == {"品牌A": 2, "品牌C": 1}

        month_unsold = dict(
            ctrl.get_count_groupby_brand(statistic_time=TimeFilterEnum.Month)
        )
        assert month_unsold == {"品牌A": 2}

        all_sold = dict(
            ctrl.get_count_groupby_brand(is_sold=1, statistic_time=TimeFilterEnum.All)
        )
        assert all_sold == {"品牌B": 1, "品牌C": 1}

        month_sold = dict(
            ctrl.get_count_groupby_brand(is_sold=1, statistic_time=TimeFilterEnum.Month)
        )
        assert month_sold == {"品牌B": 1}

        start_end = dict(
            ctrl.get_count_groupby_brand(
                is_sold=0,
                start_time=date.today() - timedelta(days=45),
                end_time=date.today() - timedelta(days=30),
            )
        )
        assert start_end == {"品牌C": 1}


class TestSettingController:
    def test_export_database_with_and_without_wave(
        self, inventory_factory, batch_factory, wave_factory, ean13_of
    ):
        batch = batch_factory("202401001", created_time=datetime(2024, 1, 1, 12, 0, 0))
        wave = wave_factory("202401010001", created_time=datetime(2024, 1, 1, 13, 0, 0))
        inv1 = inventory_factory(batch=batch, wave=wave, is_sold=1, return_times=2)
        inv2 = inventory_factory(batch=batch, wave=None, is_sold=0)
        rows = SettingController().export_database()
        assert len(rows) == 2
        by_ean = {row["ean13"]: row for row in rows}
        row1 = by_ean[ean13_of(inv1.id)]
        assert set(row1.keys()) == {
            "ean13",
            "name",
            "brand",
            "price",
            "is_sold",
            "return_times",
            "is_inventory_active",
            "created_at",
            "created_by",
            "batch_id",
            "batch_name",
            "batch_serial_number",
            "batch_created_time",
            "is_batch_active",
            "wave_id",
            "wave_name",
            "wave_serial_number",
            "wave_created_time",
            "is_wave_active",
        }
        assert row1["wave_id"] == wave.id
        assert row1["is_sold"] == 1
        assert row1["return_times"] == 2
        row2 = by_ean[ean13_of(inv2.id)]
        assert row2["wave_id"] is None
        assert row2["wave_name"] is None
        assert row2["wave_created_time"] is None
        assert row2["is_wave_active"] is None

    def test_import_database_and_progress(self, session, ean13_of):
        ean1 = ean13_of(10)
        ean2 = ean13_of(11)

        def row(ean, name, batch_id, batch_serial, wave_id=None, **extra):
            item = {
                "ean13": ean,
                "name": name,
                "brand": "牌",
                "price": 10.0,
                "is_sold": 0,
                "return_times": 0,
                "is_inventory_active": 1,
                "batch_id": batch_id,
                "batch_name": f"2024年01月第{batch_serial[-3:]}批",
                "batch_serial_number": batch_serial,
                "batch_created_time": "2024/01/01 12:00:00",
                "is_batch_active": 1,
                "wave_id": wave_id,
                "wave_name": "2024年01月01日第001波" if wave_id else None,
                "wave_serial_number": "20240101001" if wave_id else None,
                "wave_created_time": "2024/01/01 13:00:00" if wave_id else None,
                "is_wave_active": 1 if wave_id else None,
            }
            item.update(extra)
            return item

        data = [
            row(ean1, "衣", 1, "202401001"),
            row(
                ean2,
                "裤",
                2,
                "202401002",
                wave_id=2,
                is_sold=1,
                return_times=1,
                price=20.0,
                is_inventory_active=0,
            ),
        ]
        ctrl = SettingController()
        progress = []
        ctrl.import_database_progress.connect(progress.append)
        ctrl.import_database(data)
        assert progress == [50.0, 100.0]
        batches = session.query(model.Batch).order_by(model.Batch.id).all()
        waves = session.query(model.Wave).all()
        invs = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert len(batches) == 2
        assert batches[0].created_time == datetime(2024, 1, 1, 12, 0, 0)
        assert len(waves) == 1
        assert waves[0].created_time == datetime(2024, 1, 1, 13, 0, 0)
        assert [i.id for i in invs] == [10, 11]
        assert invs[0].batch_id == batches[0].id
        assert invs[0].wave_id is None
        assert invs[1].batch_id == batches[1].id
        assert invs[1].wave_id == waves[0].id
        assert invs[1].is_sold == 1
        assert invs[1].is_active == 0

    def test_import_database_reuses_batch_and_wave_cache(self, session, ean13_of):
        """同一批次/波次可被多条库存共享，只创建一条批次记录。"""
        base = {
            "name": "衣",
            "brand": "牌",
            "price": 10.0,
            "is_sold": 0,
            "return_times": 0,
            "is_inventory_active": 1,
            "batch_id": 1,
            "batch_name": "2024年01月第001批",
            "batch_serial_number": "202401001",
            "batch_created_time": "2024/01/01 12:00:00",
            "is_batch_active": 1,
            "wave_id": None,
            "wave_name": None,
            "wave_serial_number": None,
            "wave_created_time": None,
            "is_wave_active": None,
        }
        ctrl = SettingController()
        ctrl.import_database(
            [
                {**base, "ean13": ean13_of(10)},
                {**base, "ean13": ean13_of(11)},
            ]
        )
        assert session.query(model.Batch).count() == 1
        assert session.query(model.Inventory).count() == 2
        items = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert [item.batch_id for item in items] == [1, 1]

    def test_import_database_wave_cache_hit_with_unique_batches(
        self, session, ean13_of
    ):
        def row(ean, batch_id, batch_serial):
            return {
                "ean13": ean,
                "name": "衣",
                "brand": "牌",
                "price": 10.0,
                "is_sold": 1,
                "return_times": 0,
                "is_inventory_active": 1,
                "batch_id": batch_id,
                "batch_name": f"2024年01月第{batch_serial[-3:]}批",
                "batch_serial_number": batch_serial,
                "batch_created_time": "2024/01/01 12:00:00",
                "is_batch_active": 1,
                "wave_id": 2,
                "wave_name": "2024年01月01日第001波",
                "wave_serial_number": "20240101001",
                "wave_created_time": "2024/01/01 13:00:00",
                "is_wave_active": 1,
            }

        ctrl = SettingController()
        ctrl.import_database(
            [row(ean13_of(10), 1, "202401001"), row(ean13_of(11), 2, "202401002")]
        )
        assert session.query(model.Inventory).count() == 2
        assert session.query(model.Wave).count() == 1

    def test_import_empty_data(self, session):
        ctrl = SettingController()
        progress = []
        ctrl.import_database_progress.connect(progress.append)
        ctrl.import_database([])
        assert progress == []
        assert session.query(model.Inventory).count() == 0

    def test_clear_database(self, session, inventory_factory):
        inventory_factory()
        SettingController().clear_database()
        assert session.query(model.Inventory).count() == 0
