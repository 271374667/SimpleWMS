"""SettingModel 测试：配置写入、数据库导入导出与清空。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl

from src.config import cfg
from src.model.setting_model import SettingModel


class TestSettingModel:
    def test_setter_methods_write_cfg(self, tmp_path: Path):
        model = SettingModel()
        model.set_backup_path(str(tmp_path / "backup"))
        model.set_backup_auto_enabled(False)
        model.set_backup_retention_count(15)
        model.set_retrieval_path(str(tmp_path / "retrieval"))
        model.set_storage_path(str(tmp_path / "storage"))
        model.set_auto_open_export_folder(True)
        model.set_log_rotation_days(5)
        model.set_log_retention_days(20)
        model.set_email_account("a@qq.com")
        model.set_email_secret_key("key")
        model.set_sound_enabled(False)
        model.set_voice_enabled(False)
        model.set_sound_volume(30)
        model.set_voice_volume(60)
        assert Path(cfg.get(cfg.backup_path)) == tmp_path / "backup"
        assert cfg.get(cfg.backup_auto_enabled) is False
        assert cfg.get(cfg.backup_retention_count) == 15
        assert Path(cfg.get(cfg.retrieval_path)) == tmp_path / "retrieval"
        assert Path(cfg.get(cfg.storage_path)) == tmp_path / "storage"
        assert cfg.get(cfg.auto_open_export_folder) is True
        assert cfg.get(cfg.log_rotation_days) == 5
        assert cfg.get(cfg.log_retention_days) == 20
        assert cfg.get(cfg.email_account) == "a@qq.com"
        assert cfg.get(cfg.email_secret_key) == "key"
        assert cfg.get(cfg.sound_enabled) is False
        assert cfg.get(cfg.voice_enabled) is False
        assert cfg.get(cfg.sound_volume) == 30
        assert cfg.get(cfg.voice_volume) == 60

    def test_progress_signal(self):
        model = SettingModel()
        assert model.get_progress_signal() is not None

    def test_export_database_file_without_auto_open(
        self, inventory_factory, wave_factory, tmp_path: Path, opened_paths
    ):
        wave = wave_factory("20240101001")
        inventory_factory(item_name="衣", brand="牌", price=12.5, wave=wave)
        target = tmp_path / "导出" / "db.xlsx"
        target.parent.mkdir()
        SettingModel().export_database(target)
        assert target.exists()
        # 模型层不再自动弹出资源管理器，是否打开目录由设置项与 Presenter 控制
        assert opened_paths == []
        headers = [
            cell.value
            for cell in next(openpyxl.load_workbook(target).active.iter_rows(max_row=1))
        ]
        assert set(headers) == {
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

    def test_import_database_from_excel(self, session, tmp_path: Path):
        path = tmp_path / "import.xlsx"
        header = [
            "ean13",
            "name",
            "brand",
            "price",
            "is_sold",
            "return_times",
            "is_inventory_active",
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
        ]
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(header)
        ws.append(
            [
                "0000000000017",
                "衣",
                "牌",
                10.5,
                0,
                0,
                1,
                1,
                "2024年01月第001批",
                "202401001",
                "2024/01/01 12:00:00",
                1,
                None,
                None,
                None,
                None,
                None,
            ]
        )
        from src.common.database.utils.convert import EAN13Converter

        ws.append(
            [
                EAN13Converter.convert_id_to_ean13(2),
                "裤",
                "牌",
                20.0,
                1,
                1,
                0,
                2,
                "2024年01月第002批",
                "202401002",
                "2024/01/01 12:00:00",
                1,
                2,
                "2024年01月01日第001波",
                "20240101001",
                "2024/01/01 13:00:00",
                1,
            ]
        )
        wb.save(path)
        SettingModel().import_database(path)
        from src.common.database.entity import model

        items = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert [i.id for i in items] == [1, 2]
        assert items[0].item_name == "衣"
        assert items[0].wave_id is None
        assert items[0].price_cents == 1050
        assert items[0].created_at == datetime(2024, 1, 1, 12, 0, 0)
        assert items[0].created_by == "导入"
        assert items[1].item_name == "裤"
        assert items[1].wave is not None
        assert items[1].wave.created_time == datetime(2024, 1, 1, 13, 0, 0)
        assert session.query(model.Batch).count() == 2
        assert session.query(model.Wave).count() == 1

    def test_clear_database(self, session, inventory_factory):
        inventory_factory()
        SettingModel().clear_database()
        from src.common.database.entity import model

        assert session.query(model.Inventory).count() == 0
