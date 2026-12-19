"""SettingPresenter 测试：路径、字体、日志、邮箱、导入导出与用户管理入口。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

from src.config import Font, cfg
from src.presenter import setting_presenter as sp
from src.presenter.setting_presenter import SettingPresenter
from tests.presenters.helpers import ImmediateRunInThread, MessageRecorder


class FakeEmailComponent:
    result = True
    account = "a@qq.com"
    key = "secret"

    def __init__(self, parent=None):
        self.email_account = SimpleNamespace(text=lambda: FakeEmailComponent.account)
        self.email_secret_key = SimpleNamespace(text=lambda: FakeEmailComponent.key)

    def exec(self):
        return FakeEmailComponent.result


class FakeFileDialog:
    directory_result = ""
    save_result = ("", "")
    open_result = ("", "")

    @staticmethod
    def getExistingDirectory(*args, **kwargs):
        return FakeFileDialog.directory_result

    @staticmethod
    def getSaveFileName(*args, **kwargs):
        return FakeFileDialog.save_result

    @staticmethod
    def getOpenFileName(*args, **kwargs):
        return FakeFileDialog.open_result


@pytest.fixture
def setting_presenter(qapp, monkeypatch):
    monkeypatch.setattr(sp, "RunInThread", ImmediateRunInThread)
    monkeypatch.setattr(sp, "EmailSettingComponent", FakeEmailComponent)
    monkeypatch.setattr(sp, "QFileDialog", FakeFileDialog)
    FakeEmailComponent.result = True
    FakeEmailComponent.account = "a@qq.com"
    FakeEmailComponent.key = "secret"
    FakeFileDialog.directory_result = ""
    FakeFileDialog.save_result = ("", "")
    FakeFileDialog.open_result = ("", "")
    presenter = SettingPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


class TestSettingPresenterCards:
    def test_home_brand_chart_count_setting(self, setting_presenter):
        presenter, _ = setting_presenter
        view = presenter.get_view()
        assert cfg.get(cfg.home_retrieval_brand_count) == 5

        view.home_retrieval_brand_count_card.buttonGroup.buttons()[1].click()

        assert cfg.get(cfg.home_retrieval_brand_count) == 10

    def test_path_cards_cancel_and_set(self, setting_presenter, tmp_path: Path):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        # 取消选择不更新（三个路径卡片都覆盖取消分支）
        view.backup_path_card.clicked.emit()
        view.retrieval_path_card.clicked.emit()
        view.storage_path_card.clicked.emit()
        assert rec.infobars == []

        for attr, cfg_name, card_attr, title in [
            ("设置备份", "backup_path", "backup_path_card", "备份路径已经设置为"),
            (
                "设置出库",
                "retrieval_path",
                "retrieval_path_card",
                "出库文件保存路径已经设置为",
            ),
            (
                "设置入库",
                "storage_path",
                "storage_path_card",
                "入库文件保存路径已经设置为",
            ),
        ]:
            target = tmp_path / attr
            target.mkdir()
            FakeFileDialog.directory_result = str(target)
            card = getattr(view, card_attr)
            card.clicked.emit()
            assert Path(cfg.get(getattr(cfg, cfg_name))) == target
            assert card.contentLabel.text() == str(target)
            assert rec.has_infobar("success", "设置成功", title + str(target))

    def test_font_and_log_cards(self, setting_presenter):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        # 直接调用槽：optionChanged 信号声明要求 OptionsConfigItem 类型，这里验证槽本身逻辑
        presenter._font_card_value_changed(Font.BOLD)
        assert cfg.get(cfg.font) is Font.BOLD
        assert rec.has_infobar("success", "设置成功", "字体已经设置")

        view.log_rotation_days_card.valueChanged.emit(5)
        view.log_retention_days_card.valueChanged.emit(20)
        assert cfg.get(cfg.log_rotation_days) == 5
        assert cfg.get(cfg.log_retention_days) == 20

    def test_audio_cards_update_cfg_and_call_audio_service(
        self, setting_presenter, monkeypatch
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        calls: list[str] = []
        fake_audio = SimpleNamespace(
            reload_settings=lambda: calls.append("reload"),
            test_voice=lambda: calls.append("test"),
        )
        monkeypatch.setattr(
            sp.AudioService,
            "instance",
            classmethod(lambda cls: fake_audio),
        )
        view.sound_enabled_card.setChecked(False)
        view.voice_enabled_card.setChecked(False)
        view.sound_volume_card.valueChanged.emit(25)
        view.voice_volume_card.valueChanged.emit(85)
        view.voice_test_card.clicked.emit()
        assert cfg.get(cfg.sound_enabled) is False
        assert cfg.get(cfg.voice_enabled) is False
        assert cfg.get(cfg.sound_volume) == 25
        assert cfg.get(cfg.voice_volume) == 85
        assert calls.count("reload") >= 4
        assert calls.count("test") == 1

    def test_email_setting_cancel_and_confirm(self, setting_presenter):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        FakeEmailComponent.result = False
        view.email_account_card.clicked.emit()
        assert cfg.get(cfg.email_account) != "a@qq.com"
        assert rec.infobars == []

        FakeEmailComponent.result = True
        FakeEmailComponent.account = "mail@qq.com"
        FakeEmailComponent.key = "secret-key"
        view.email_account_card.clicked.emit()
        assert cfg.get(cfg.email_account) == "mail@qq.com"
        assert cfg.get(cfg.email_secret_key) == "secret-key"
        assert rec.has_infobar("success", "设置成功", "邮箱设置成功")

    def test_user_manager_card_shows_component(self, setting_presenter, monkeypatch):
        presenter, _ = setting_presenter
        shown = []
        component = presenter._user_manager_component
        monkeypatch.setattr(component.get_view(), "show", lambda: shown.append(True))
        presenter.get_view().user_manager_card.clicked.emit()
        assert shown == [True]

    def test_check_update_card_opens_update_dialog(
        self, setting_presenter, monkeypatch
    ):
        presenter, _ = setting_presenter
        opened = []
        monkeypatch.setattr(
            presenter._update_presenter,
            "open",
            lambda parent: opened.append(parent),
        )
        presenter.get_view().check_update_card.clicked.emit()
        assert opened == [presenter.get_view()]


class TestSettingPresenterImportExport:
    def test_export_database_cancel_and_success(
        self, setting_presenter, tmp_path: Path, inventory_factory, opened_paths
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        inventory_factory()
        # 取消
        view.export_database_card.clicked.emit()
        assert rec.has_infobar(
            "info", "导出取消", "您没有选择任何路径,已经取消导出数据库"
        )
        # 成功
        target = tmp_path / "export" / "db.xlsx"
        target.parent.mkdir()
        FakeFileDialog.save_result = (str(target), "Excel Files (*.xlsx)")
        view.export_database_card.clicked.emit()
        assert target.exists()
        assert rec.has_infobar("success", "导出成功", f"数据库已经导出到{target}")
        assert opened_paths == [str(target.parent)]

    def test_import_database_cancel_confirm_and_success(
        self, setting_presenter, tmp_path: Path, inventory_factory, session
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        inventory_factory(item_name="旧数据")
        # 未选择文件
        view.import_database_card.clicked.emit()
        assert rec.has_infobar(
            "info", "导入取消", "您没有选择任何文件,已经取消导入数据库"
        )
        # 选择文件但确认取消
        path = tmp_path / "import.xlsx"
        FakeFileDialog.open_result = (str(path), "Excel Files (*.xlsx)")
        rec.dialog_result = False
        view.import_database_card.clicked.emit()
        assert rec.has_infobar("info", "导入取消", "您取消了导入数据库")
        from src.common.database.entity import model

        assert session.query(model.Inventory).count() == 1

        # 构造合法导入文件并确认导入
        from src.common.database.utils.convert import EAN13Converter

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(
            [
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
        )
        ws.append(
            [
                EAN13Converter.convert_id_to_ean13(5),
                "导入衣",
                "牌",
                12.5,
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
        wb.save(path)
        rec.dialog_result = True
        view.import_database_card.clicked.emit()
        assert rec.has_infobar("success", "导入成功", f"数据库已经导入从{path}")
        assert view.get_progress_bar().getVal() == 100
        assert session.query(model.Inventory).count() == 1
        assert session.query(model.Inventory).one().item_name == "导入衣"

    def test_getters(self, setting_presenter):
        presenter, _ = setting_presenter
        assert presenter.get_view() is not None
        assert presenter.get_model() is not None
