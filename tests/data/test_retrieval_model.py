"""RetrievalModel 测试：查询、波次读取与出库导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl

from src.config import cfg
from src.model.retrieval_model import RetrievalModel


class TestRetrievalModel:
    def test_query_and_helpers(
        self, inventory_factory, batch_factory, wave_factory, ean13_of
    ):
        batch = batch_factory("202401001", created_time=datetime(2024, 1, 2, 3, 4, 5))
        inv = inventory_factory(
            item_name="衣", brand="牌", price=12.0, batch=batch, is_sold=0
        )
        ean = ean13_of(inv.id)
        model = RetrievalModel()
        data = model.get_inventory_by_ean13(ean)
        assert data is not None and data.name == "衣" and data.ean13 == ean
        assert model.get_inventory_by_ean13("0000000000999") is None
        assert model.is_inventory_sold(ean) is False
        assert model.is_inventory_sold("0000000000999") is False
        assert model.is_real_ean13(ean) is True
        assert model.is_real_ean13("0000000000018") is False

        inv.is_sold = 1
        from src.common.database import Session

        Session.commit()
        assert model.is_inventory_sold(ean) is True

        serial = model.get_wave_lastest_serial_number()
        now = datetime.now()
        assert serial == f"{now.year}{now.month:02d}{now.day:02d}001"
        assert model.get_wave_lastest_number() == 1
        assert model.get_lastest_wave_name() == serial

    def test_export_data_updates_database_and_excel(
        self,
        session,
        inventory_factory,
        batch_factory,
        wave_factory,
        opened_paths,
        ean13_of,
    ):
        batch = batch_factory("202401001", created_time=datetime(2024, 1, 1, 12, 0, 0))
        inv = inventory_factory(
            item_name="出库衣",
            brand="牌",
            price=10.0,
            batch=batch,
            is_sold=0,
        )
        inv2 = inventory_factory(
            item_name="出库衣2",
            brand="牌",
            price=20.0,
            batch=batch,
            is_sold=0,
        )
        existing_wave = wave_factory("20240101001", wave_name="旧波次名")
        data = [
            {
                "name": "出库衣",
                "brand": "牌",
                "price": "10.0",
                "wave_serial_number": "20240101001",
                "storage_time": "2024-01-01 12:00:00",
                "ean13": ean13_of(inv.id),
            },
            {
                "name": "出库衣2",
                "brand": "牌",
                "price": "20.0",
                "wave_serial_number": "20240101002",
                "storage_time": "2024-01-01 12:00:00",
                "ean13": ean13_of(inv2.id),
            },
        ]
        model = RetrievalModel()
        exported_path = model.export_data(data)  # type: ignore[arg-type]
        session.refresh(inv)
        session.refresh(inv2)
        assert inv.is_sold == 1
        assert inv.wave_id == existing_wave.id
        assert inv2.is_sold == 1
        assert inv2.wave.wave_serial_number == "20240101002"
        from src.common.database.entity import model as db_model

        new_wave = (
            session.query(db_model.Wave)
            .filter(db_model.Wave.wave_serial_number == "20240101002")
            .one()
        )
        assert new_wave.wave_name == "2024年01月01日第002波"

        retrieval_dir = Path(cfg.get(cfg.retrieval_path))
        files = list(retrieval_dir.glob("出库信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert rows[0] == ("名称", "品牌", "价格", "波次名称", "入库时间", "EAN13")
        assert rows[1][3] == "2024年01月01日第001波"
        assert rows[2][3] == "2024年01月01日第002波"
        assert isinstance(rows[1][2], (int, float)) and rows[1][2] == 10.0
        assert isinstance(rows[1][4], datetime)
        assert rows[1][4] == datetime(2024, 1, 1, 12, 0, 0)
        assert exported_path == files[0]
        assert opened_paths == []
