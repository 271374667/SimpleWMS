"""ReturnModel 测试：退货查询、校验与退货导出。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from src.config import cfg
from src.model.return_model import ReturnModel
from src.model.return_validation_error import ReturnValidationError


class TestReturnModel:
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
        model = ReturnModel()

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
        exported_path = ReturnModel().export_return_data([row])  # type: ignore[list-item]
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
        assert exported_path == files[0]
        assert opened_paths == []

    def test_helper_delegates(self, inventory_factory, ean13_of):
        inv = inventory_factory(is_sold=1)
        ean = ean13_of(inv.id)
        model = ReturnModel()
        assert model.is_real_ean13(ean) is True
        assert model.is_real_ean13("0000000000018") is False
        assert model.is_inventory_sold(ean) is True
        assert model.is_inventory_sold("0000000000999") is False

    def test_export_return_data_rejects_bad_row(self):
        with pytest.raises(ValueError, match="退货数据格式错误"):
            ReturnModel().export_return_data([{"name": "衣"}])  # type: ignore[list-item]

    def test_export_return_data_rejects_whole_batch_without_db_write(
        self, session, inventory_factory, wave_factory, ean13_of
    ):
        wave = wave_factory("20240101001")
        sold = inventory_factory(
            item_name="可退衣",
            brand="牌",
            price=10.0,
            is_sold=1,
            return_times=1,
            wave=wave,
        )
        unsold = inventory_factory(
            item_name="未出库衣",
            brand="牌",
            price=20.0,
            is_sold=0,
        )

        def make_row(inventory) -> dict[str, object]:
            return {
                "name": str(inventory.item_name),
                "brand": str(inventory.brand),
                "price": str(inventory.price),
                "storage_time": "2024-01-01 12:00:00",
                "return_times": str(inventory.return_times),
                "batch_serial_number": inventory.batch.batch_serial_number,
                "wave_serial_number": "",
                "ean13": ean13_of(inventory.id),
            }

        with pytest.raises(ReturnValidationError) as exc_info:
            ReturnModel().export_return_data(
                [make_row(sold), make_row(unsold)]  # type: ignore[list-item]
            )

        failures = exc_info.value.failures
        assert len(failures) == 1
        assert failures[0].ean13 == ean13_of(unsold.id)
        assert failures[0].reason == "商品未出库，无法退货"
        assert "已整批取消本次退货" in str(exc_info.value)

        session.expire_all()
        sold = session.get(type(sold), sold.id)
        unsold = session.get(type(unsold), unsold.id)
        assert sold.is_sold == 1 and sold.return_times == 1 and sold.wave_id is not None
        assert unsold.is_sold == 0 and unsold.return_times == 0
        storage_dir = Path(cfg.get(cfg.storage_path))
        assert list(storage_dir.glob("退货信息*.xlsx")) == []
