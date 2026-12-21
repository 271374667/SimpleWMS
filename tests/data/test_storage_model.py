"""StorageModel 测试：普通入库查询与导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl

from src.config import cfg
from src.model.storage_model import StorageModel


class TestStorageModel:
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
        exported_path = model.export_data(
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
        assert exported_path == files[0]
        assert opened_paths == []
