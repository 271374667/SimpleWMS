"""批量写库事务测试：入库、出库、退货与导入替换失败时整体回滚。"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import text

from src.common.database.controller.retrieval_controller import RetrievalController
from src.common.database.controller.setting_controller import SettingController
from src.common.database.controller.storage_controller import StorageController
from src.common.database.entity import model
from src.common.database.service.set_model_service import SetModelService


class TestStorageBatchTransaction:
    def test_export_to_database_failure_rolls_back_all(self, session):
        session.execute(
            text(
                "CREATE TRIGGER fail_inventory_insert BEFORE INSERT ON inventory "
                "WHEN NEW.item_name = '坏商品' "
                "BEGIN SELECT RAISE(ABORT, 'insert failed'); END"
            )
        )
        session.commit()
        with pytest.raises(Exception, match="insert failed"):
            StorageController().export_to_database(
                [
                    ("正常商品", "牌", 10.0, "202401001"),
                    ("坏商品", "牌", 20.0, "202401001"),
                ]
            )
        assert session.query(model.Inventory).count() == 0
        assert session.query(model.Batch).count() == 0


class TestRetrievalBatchTransaction:
    def test_set_inventories_missing_ean13_rejects_whole_batch(
        self, session, inventory_factory, ean13_of
    ):
        first = inventory_factory(item_name="衣")
        second = inventory_factory(item_name="裤")
        with pytest.raises(ValueError, match="不存在"):
            RetrievalController().set_inventories_sold(
                [
                    (ean13_of(first.id), "20240101001"),
                    (ean13_of(999999), "20240101001"),
                ]
            )
        session.refresh(first)
        session.refresh(second)
        assert first.is_sold == 0 and second.is_sold == 0
        assert session.query(model.Wave).count() == 0

    def test_set_inventories_failure_rolls_back_previous_rows(
        self, session, inventory_factory, ean13_of
    ):
        first = inventory_factory(item_name="衣", is_sold=0)
        second = inventory_factory(item_name="裤", is_sold=0)
        # SQLite 触发器不能绑定参数，按具体 id 拼接
        session.execute(
            text(
                "CREATE TRIGGER fail_inventory_update BEFORE UPDATE ON inventory "
                f"WHEN NEW.id = {second.id} "
                "BEGIN SELECT RAISE(ABORT, 'update failed'); END"
            )
        )
        session.commit()
        with pytest.raises(Exception, match="update failed"):
            RetrievalController().set_inventories_sold(
                [
                    (ean13_of(first.id), "20240101001"),
                    (ean13_of(second.id), "20240101001"),
                ]
            )
        session.expire_all()
        first_reloaded = session.get(model.Inventory, first.id)
        second_reloaded = session.get(model.Inventory, second.id)
        assert first_reloaded is not None and first_reloaded.is_sold == 0
        assert second_reloaded is not None and second_reloaded.is_sold == 0
        assert session.query(model.Wave).count() == 0


class TestReturnBatchTransaction:
    def test_return_batch_missing_ean13_rejects_all(
        self, session, inventory_factory, wave_factory, ean13_of
    ):
        wave = wave_factory("20240101001")
        inv = inventory_factory(is_sold=1, return_times=1, wave=wave)
        failures = SetModelService().set_inventories_return_and_sold(
            [ean13_of(inv.id), ean13_of(999999)]
        )
        assert len(failures) == 1
        assert failures[0].reason == "商品不存在"
        session.refresh(inv)
        assert inv.is_sold == 1
        assert inv.return_times == 1
        assert inv.wave_id == wave.id


class TestImportReplaceTransaction:
    def test_import_clear_existing_failure_restores_old_data(self, session):
        from src.common.database.entity import model as db_model

        batch = db_model.Batch(
            batch_serial_number="202401001",
            batch_name="2024年01月第001批",
            created_time=datetime(2024, 1, 1, 12, 0, 0),
        )
        session.add(batch)
        session.flush()
        old = db_model.Inventory(
            item_name="旧数据",
            brand="牌",
            price=10.0,
            batch_id=batch.id,
        )
        session.add(old)
        session.commit()
        session.execute(
            text(
                "CREATE TRIGGER fail_import_insert BEFORE INSERT ON inventory "
                "WHEN NEW.item_name = '导入失败' "
                "BEGIN SELECT RAISE(ABORT, 'import failed'); END"
            )
        )
        session.commit()

        row = {
            "name": "导入失败",
            "brand": "牌",
            "price": 10.0,
            "is_sold": 0,
            "return_times": 0,
            "is_inventory_active": 1,
            "batch_id": 99,
            "batch_name": "2024年02月第001批",
            "batch_serial_number": "202402001",
            "batch_created_time": "2024/02/01 12:00:00",
            "is_batch_active": 1,
            "wave_id": None,
            "wave_name": None,
            "wave_serial_number": None,
            "wave_created_time": None,
            "is_wave_active": None,
            "ean13": "0000000000152",
        }
        with pytest.raises(Exception, match="import failed"):
            SettingController().import_database([row], clear_existing=True)

        session.expire_all()
        items = session.query(db_model.Inventory).all()
        assert [item.item_name for item in items] == ["旧数据"]
        assert session.query(db_model.Batch).count() == 1


class TestProductSuggestions:
    def test_recent_product_suggestions_dedup_and_recent_first(
        self, batch_factory, inventory_factory
    ):
        from src.common.database.controller.storage_controller import StorageController
        from src.model.storage_model import StorageModel

        batch = batch_factory("202401001")
        inventory_factory(item_name="旧衣", brand="旧牌", price=10.0, batch=batch)
        inventory_factory(item_name="新衣", brand="新牌", price=20.0, batch=batch)
        inventory_factory(item_name="新衣", brand="新牌", price=20.0, batch=batch)
        suggestions = StorageController().get_recent_product_suggestions(limit=10)
        assert suggestions[0] == ("新衣", "新牌", 20.0)
        assert suggestions.count(("新衣", "新牌", 20.0)) == 1
        assert ("旧衣", "旧牌", 10.0) in suggestions
        assert StorageModel().get_recent_product_suggestions(limit=1) == [
            ("新衣", "新牌", 20.0)
        ]
