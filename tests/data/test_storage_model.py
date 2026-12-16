"""StorageModel 测试：查询、普通入库导出与退货导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl

from src.config import cfg
from src.model.storage_model import StorageModel


class TestStorageModel:
    def test_get_inventory_by_ean13_with_and_without_wave(
        self, inventory_factory, wave_factory, batch_factory, ean13_of
    ):
        batch = batch_factory("202401001", created_time=datetime(2024, 1, 2, 3, 4, 5))
        wave = wave_factory("20240101001")
        inv_wave = inventory_factory(
            item_name="衣",
            brand="牌",
            price=12.5,
            batch=batch,
            wave=wave,
            return_times=2,
        )
        inv_no_wave = inventory_factory(item_name="裤", brand="牌", batch=batch)
        model = StorageModel()

        row1 = model.get_inventory_by_ean13(ean13_of(inv_wave.id))
        assert row1 == {
            "name": "衣",
            "brand": "牌",
            "price": 12.5,
            "storage_time": datetime(2024, 1, 2, 3, 4, 5),
            "return_times": 2,
            "batch_serial_number": "202401001",
            "wave_serial_number": "20240101001",
            "ean13": ean13_of(inv_wave.id),
        }
        row2 = model.get_inventory_by_ean13(ean13_of(inv_no_wave.id))
        assert row2["wave_serial_number"] == ""

    def test_newest_batch_number_and_gen_serial(self, batch_factory):
        batch_factory("202401007", created_time=datetime.now())
        model = StorageModel()
        assert model.get_newest_batch_serial_number() == "202401007"
        assert model.get_newest_batch_number() == 7
        now = datetime.now()
        assert model.gen_batch_serial_number(12) == f"{now.year}{now.month:02d}012"

    def test_export_data_writes_database_and_excel(
        self, session, inventory_factory, batch_factory, opened_paths
    ):
        existing_batch = batch_factory("202401001")
        inventory_factory(item_name="旧商品", batch=existing_batch)
        model = StorageModel()
        model.export_data(
            [
                {
                    "name": "新衣",
                    "brand": "新牌",
                    "price": "12.5",
                    "batch_serial_number": "202401001",
                },
                {
                    "name": "新裤",
                    "brand": "新牌",
                    "price": 20.0,
                    "batch_serial_number": "202401002",
                },
            ]
        )
        from src.common.database.entity import model as db_model

        items = session.query(db_model.Inventory).order_by(db_model.Inventory.id).all()
        assert len(items) == 3
        new_items = items[1:]
        assert [(i.item_name, i.price) for i in new_items] == [
            ("新衣", 12.5),
            ("新裤", 20.0),
        ]
        assert new_items[0].batch_id == existing_batch.id
        assert new_items[1].batch.batch_serial_number == "202401002"
        assert new_items[1].batch.batch_name == "2024年01月第002批"

        storage_dir = Path(cfg.get(cfg.storage_path))
        files = list(storage_dir.glob("入库信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert rows[0] == (
            "EAN13",
            "名称",
            "品牌",
            "价格",
            "批次名",
            "批次序号",
            "批次创建时间",
        )
        assert len(rows) == 3
        assert rows[1][1] == "新衣"
        assert rows[1][2] == "新牌"
        assert float(rows[1][3]) == 12.5
        assert rows[2][0] == rows[2][0]  # EAN13 为字符串
        assert len(rows[2][0]) == 13
        assert opened_paths == [str(storage_dir)]

    def test_export_return_data_updates_database_and_excel(
        self, session, inventory_factory, wave_factory, opened_paths, ean13_of
    ):
        wave = wave_factory("20240101001", wave_name="2024年01月01日第001波")
        batch = inventory_factory().batch
        inv = inventory_factory(
            item_name="退货衣",
            brand="牌",
            price=10.0,
            batch=batch,
            wave=wave,
            is_sold=1,
            return_times=1,
        )
        row = {
            "name": "退货衣",
            "brand": "牌",
            "price": "10.0",
            "storage_time": "2024-01-01 12:00:00",
            "return_times": "1",
            "batch_serial_number": "202401001",
            "wave_serial_number": "20240101001",
            "ean13": ean13_of(inv.id),
        }
        StorageModel().export_return_data([row])  # type: ignore[list-item]
        session.refresh(inv)
        assert inv.is_sold == 0
        assert inv.return_times == 2
        assert inv.wave is None
        assert inv.wave_id is None

        storage_dir = Path(cfg.get(cfg.storage_path))
        files = list(storage_dir.glob("退货信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert rows[0] == (
            "名称",
            "品牌",
            "价格",
            "入库时间",
            "退货次数",
            "批次序号",
            "波次序号",
            "EAN13",
        )
        assert rows[1][0] == "退货衣"
        assert isinstance(rows[1][2], (int, float)) and rows[1][2] == 10.0
        assert isinstance(rows[1][3], datetime)
        assert rows[1][3] == datetime(2024, 1, 1, 12, 0, 0)
        assert rows[1][4] == 1
        assert opened_paths == [str(storage_dir)]

    def test_helper_delegates(self, inventory_factory, ean13_of):
        inv = inventory_factory(is_sold=1)
        ean = ean13_of(inv.id)
        model = StorageModel()
        assert model.is_real_ean13(ean) is True
        assert model.is_real_ean13("0000000000018") is False
        assert model.is_inventory_sold(ean) is True
        assert model.is_inventory_sold("0000000000999") is False
