"""逐件入库时间、操作人、金额分与统计时间口径测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

from src.common.database.controller.database_plugin_controller import (
    DatabasePluginController,
)
from src.common.database.controller.home_controller import HomeController
from src.common.database.controller.setting_controller import SettingController
from src.common.database.entity import model
from src.config import cfg
from src.core.wms_dataclass import BasicSearchParameterDataclass
from src.model.storage_model import StorageModel


class TestStorageOperator:
    def test_storage_export_records_operator_created_at_and_cents(
        self, session, tmp_path
    ):
        cfg.set(cfg.storage_path, str(tmp_path))
        before = datetime.now()
        StorageModel(operator="张三").export_data(
            [
                {
                    "name": "衣",
                    "brand": "牌",
                    "price": 12.5,
                    "batch_serial_number": "202401001",
                }
            ]
        )
        session.expire_all()
        inventory = session.query(model.Inventory).one()
        assert inventory.created_by == "张三"
        assert inventory.created_at >= before
        assert inventory.price_cents == 1250

    def test_setting_controller_exports_and_imports_new_fields(
        self, session, inventory_factory, ean13_of
    ):
        inv = inventory_factory(item_name="衣", brand="牌", price=12.5)
        created_at = datetime(2024, 2, 3, 4, 5, 6)
        inv.created_at = created_at
        inv.created_by = "李四"
        session.commit()
        row = SettingController().export_database()[0]
        assert row["created_at"] == created_at
        assert row["created_by"] == "李四"
        assert row["price"] == 12.5

        item = {
            "ean13": ean13_of(99),
            "name": "导入衣",
            "brand": "牌",
            "price": 20.5,
            "is_sold": 0,
            "return_times": 0,
            "is_inventory_active": 1,
            "created_at": "2024/03/04 05:06:07",
            "created_by": "王五",
            "batch_id": 5,
            "batch_name": "2024年03月第001批",
            "batch_serial_number": "202403001",
            "batch_created_time": "2024/03/01 10:00:00",
            "is_batch_active": 1,
            "wave_id": None,
            "wave_name": None,
            "wave_serial_number": None,
            "wave_created_time": None,
            "is_wave_active": None,
        }
        SettingController().import_database([item], clear_existing=True)
        session.expire_all()
        imported = session.query(model.Inventory).one()
        assert imported.price_cents == 2050
        assert imported.created_at == datetime(2024, 3, 4, 5, 6, 7)
        assert imported.created_by == "王五"


class TestStatisticsTimeBasis:
    def test_home_storage_and_basic_search_switch_basis(
        self, session, batch_factory, inventory_factory
    ):
        old_time = datetime.now() - timedelta(days=40)
        batch = batch_factory("202401001", created_time=old_time)
        item_time = datetime.now() - timedelta(hours=1)
        inv = inventory_factory(
            item_name="衣", brand="牌", price=10.0, batch=batch
        )
        inv.created_at = item_time
        inv.created_by = "张三"
        session.commit()

        cfg.set(cfg.statistics_time_basis, "batch")
        assert HomeController().get_current_storage() == 0
        batch_rows = DatabasePluginController().get_basic_search_data(
            BasicSearchParameterDataclass()
        )
        assert batch_rows[0].入库时间 == old_time
        assert batch_rows[0].操作人 == "张三"

        cfg.set(cfg.statistics_time_basis, "item")
        assert HomeController().get_current_storage() == 1
        item_rows = DatabasePluginController().get_basic_search_data(
            BasicSearchParameterDataclass()
        )
        assert item_rows[0].入库时间 == item_time
        assert item_rows[0].操作人 == "张三"
        monthly_rows = HomeController().get_current_storage_card_data()
        assert monthly_rows[0]["storage_number"] == 1

    def test_unsalable_stay_days_uses_item_time_when_selected(
        self, session, batch_factory, inventory_factory
    ):
        old_time = datetime.now() - timedelta(days=40)
        batch = batch_factory("202401001", created_time=old_time)
        inv = inventory_factory(
            item_name="衣", brand="牌", price=10.0, batch=batch, is_sold=0
        )
        inv.created_at = datetime.now() - timedelta(days=1)
        session.commit()

        cfg.set(cfg.statistics_time_basis, "batch")
        batch_rows = DatabasePluginController().get_unsalable_data()
        assert batch_rows[0].入库天数 >= 39

        cfg.set(cfg.statistics_time_basis, "item")
        item_rows = DatabasePluginController().get_unsalable_data()
        assert item_rows[0].入库天数 <= 2
