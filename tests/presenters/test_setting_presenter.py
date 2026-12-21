"""SettingPresenter 测试：路径、字体、日志、邮箱、导入导出与用户管理入口。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.config import cfg
from src.presenter import setting_presenter as sp
from src.presenter.setting_presenter import SettingPresenter
from tests.presenters.helpers import (
    AudioRecorder,
    ImmediateQThreadWithReturn,
    MessageRecorder,
)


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


class FakeSignal:
    def __init__(self) -> None:
        self.slots: list = []

    def connect(self, slot) -> None:
        self.slots.append(slot)

    def emit(self, *args) -> None:
        for slot in list(self.slots):
            slot(*args)


class FakeBackupDialog:
    instances: list = []

    def __init__(self, parent=None) -> None:
        self.parent = parent
        self.path = ""
        self.auto_enabled = True
        self.retention = 30
        self.backups: list = []
        self.status = ""
        self.busy = False
        self.exec_called = False
        self.backup_now_requested = FakeSignal()
        self.restore_requested = FakeSignal()
        self.change_path_requested = FakeSignal()
        self.open_folder_requested = FakeSignal()
        self.auto_backup_changed = FakeSignal()
        self.retention_changed = FakeSignal()
        FakeBackupDialog.instances.append(self)

    def set_backup_path(self, path: str) -> None:
        self.path = path

    def set_auto_enabled(self, enabled: bool) -> None:
        self.auto_enabled = enabled

    def set_retention(self, count: int) -> None:
        self.retention = count

    def set_backups(self, backups: list) -> None:
        self.backups = list(backups)

    def set_status(self, text: str) -> None:
        self.status = text

    def set_busy(self, is_busy: bool) -> None:
        self.busy = is_busy

    def exec(self) -> int:
        self.exec_called = True
        return 0


@pytest.fixture
def setting_presenter(qapp, monkeypatch):
    monkeypatch.setattr(sp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    monkeypatch.setattr(sp, "EmailSettingComponent", FakeEmailComponent)
    monkeypatch.setattr(sp, "QFileDialog", FakeFileDialog)
    monkeypatch.setattr(sp, "BackupDialog", FakeBackupDialog)
    FakeBackupDialog.instances = []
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


@pytest.fixture
def setting_audio(monkeypatch):
    rec = AudioRecorder()
    monkeypatch.setattr(
        "src.utils.audio_service.AudioService.instance",
        classmethod(lambda cls: rec),
    )
    return rec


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
        # 取消选择不更新（出库/入库两个路径卡片）
        view.retrieval_path_card.clicked.emit()
        view.storage_path_card.clicked.emit()
        assert rec.infobars == []

        for attr, cfg_name, card_attr, title in [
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

    def test_export_path_rejects_backup_directory(
        self, setting_presenter, tmp_path: Path
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        backup_dir = Path(cfg.get(cfg.backup_path))
        FakeFileDialog.directory_result = str(backup_dir)

        original_storage = cfg.get(cfg.storage_path)
        original_retrieval = cfg.get(cfg.retrieval_path)
        view.storage_path_card.clicked.emit()
        view.retrieval_path_card.clicked.emit()

        assert cfg.get(cfg.storage_path) == original_storage
        assert cfg.get(cfg.retrieval_path) == original_retrieval
        assert len(rec.infobars) == 2
        for kind, title, content in rec.infobars:
            assert kind == "error"
            assert title == "路径冲突"
            assert "不能与备份路径相同或互相包含" in content
            assert Path(content.split("：", 1)[1]) == backup_dir

    def test_log_cards(self, setting_presenter):
        presenter, rec = setting_presenter
        view = presenter.get_view()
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

    def test_audio_device_combo_updates_cfg_and_reloads(
        self, setting_presenter, monkeypatch
    ):
        presenter, _ = setting_presenter
        view = presenter.get_view()
        calls: list[str] = []
        fake_audio = SimpleNamespace(reload_settings=lambda: calls.append("reload"))
        monkeypatch.setattr(
            sp.AudioService,
            "instance",
            classmethod(lambda cls: fake_audio),
        )
        view.set_audio_output_devices([("dev-1", "扬声器"), ("dev-2", "耳机")])
        view.set_audio_output_device("")
        index = view.audio_device_combo.findData("dev-2")
        view.audio_device_combo.setCurrentIndex(index)
        assert cfg.get(cfg.audio_output_device) == "dev-2"
        assert calls == ["reload"]
        view.audio_device_combo.setCurrentIndex(0)
        assert cfg.get(cfg.audio_output_device) == ""
        assert calls == ["reload", "reload"]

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


class TestSettingPresenterBackupDialog:
    def test_backup_card_opens_dialog_with_current_settings(
        self, setting_presenter, tmp_path: Path
    ):
        presenter, _ = setting_presenter
        FakeBackupDialog.instances = []
        presenter.get_view().backup_path_card.clicked.emit()
        assert len(FakeBackupDialog.instances) == 1
        dialog = FakeBackupDialog.instances[0]
        assert dialog.parent is presenter.get_view()
        assert Path(dialog.path) == Path(cfg.get(cfg.backup_path))
        assert dialog.auto_enabled is True
        assert dialog.retention == 30
        assert dialog.backups == []
        assert dialog.exec_called is True
        assert presenter._backup_dialog is None

    def test_change_path_auto_and_retention_settings(
        self, setting_presenter, tmp_path: Path, opened_paths
    ):
        presenter, rec = setting_presenter
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]

        new_dir = tmp_path / "new_backup"
        FakeFileDialog.directory_result = str(new_dir)
        dialog.change_path_requested.emit()
        assert Path(cfg.get(cfg.backup_path)) == new_dir
        assert dialog.path == str(new_dir)
        assert presenter.get_view().backup_path_card.contentLabel.text() == str(new_dir)

        dialog.auto_backup_changed.emit(False)
        dialog.retention_changed.emit(15)
        assert cfg.get(cfg.backup_auto_enabled) is False
        assert cfg.get(cfg.backup_retention_count) == 15

        dialog.open_folder_requested.emit()
        assert opened_paths == [str(new_dir)]

    def test_backup_path_rejects_export_directory(
        self, setting_presenter, tmp_path: Path
    ):
        presenter, _ = setting_presenter
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]
        original_backup = cfg.get(cfg.backup_path)
        FakeFileDialog.directory_result = str(Path(cfg.get(cfg.storage_path)))

        dialog.change_path_requested.emit()

        assert cfg.get(cfg.backup_path) == original_backup
        assert dialog.path == str(Path(original_backup))
        assert "不能与入库/出库文件保存路径相同或互相包含" in dialog.status

    def test_backup_now_success_and_failure(
        self, setting_presenter, tmp_path: Path, inventory_factory, monkeypatch
    ):
        from src.common.backup_manager import BackupError

        presenter, rec = setting_presenter
        inventory_factory()
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]

        dialog.backup_now_requested.emit()
        backups = list(
            Path(cfg.get(cfg.backup_path)).glob("SimpleWMS_backup_*_manual.db")
        )
        assert len(backups) == 1
        assert dialog.status.startswith("备份成功")
        assert len(dialog.backups) == 1

        # 模拟备份过程抛出可预期错误
        def fail_backup(reason: str = "manual"):
            raise BackupError("磁盘空间不足")

        monkeypatch.setattr(presenter._backup_manager, "create_backup", fail_backup)
        dialog.backup_now_requested.emit()
        assert "备份失败" in dialog.status
        assert rec.error_dialogs and rec.error_dialogs[-1][0] == "备份失败"

    def test_restore_selected_backup_and_restart(
        self, setting_presenter, inventory_factory, session, monkeypatch
    ):
        from src.common.database.entity import model
        from src.common.backup_manager import BackupManager

        presenter, rec = setting_presenter
        keep = inventory_factory(item_name="备份内商品")
        keep_id = keep.id
        manager = BackupManager()
        backup = manager.create_backup("manual")

        extra = inventory_factory(item_name="备份后新增")
        extra_id = extra.id

        restarted: list[bool] = []
        quit_calls: list[bool] = []

        class FakeAppInstance:
            @staticmethod
            def quit() -> None:
                quit_calls.append(True)

        class FakeQApplication:
            @staticmethod
            def instance():
                return FakeAppInstance()

        monkeypatch.setattr(sp, "QApplication", FakeQApplication)
        monkeypatch.setattr(
            sp.AppRestarter,
            "restart",
            staticmethod(lambda: restarted.append(True) or True),
        )

        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]
        rec.dialog_results = [True, True]
        dialog.restore_requested.emit(str(backup.path))

        assert restarted == [True]
        assert quit_calls == [True]
        session.expire_all()
        ids = {item.id for item in session.query(model.Inventory).all()}
        assert keep_id in ids
        assert extra_id not in ids
        backup_files = list(Path(cfg.get(cfg.backup_path)).glob("*"))
        assert any("_before_restore" in p.name for p in backup_files)
        assert any("_before_import" not in p.name for p in backup_files)

    def test_backup_now_voice_feedback(
        self, setting_presenter, setting_audio, inventory_factory, monkeypatch
    ):
        from src.common.backup_manager import BackupError

        presenter, _ = setting_presenter
        inventory_factory()
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]

        dialog.backup_now_requested.emit()
        assert setting_audio.effects[-1] is SoundEffect.SUCCESS
        assert setting_audio.spoken[-1] == SpeechText.SYS_BACKUP_SUCCESS

        setting_audio.effects.clear()
        setting_audio.spoken.clear()

        def fail_backup(reason: str = "manual"):
            raise BackupError("磁盘空间不足")

        monkeypatch.setattr(presenter._backup_manager, "create_backup", fail_backup)
        dialog.backup_now_requested.emit()
        assert setting_audio.effects[-1] is SoundEffect.ERROR
        assert setting_audio.spoken[-1] == SpeechText.SYS_BACKUP_FAIL

    def test_restore_voice_feedback_confirm_cancel_and_failure(
        self, setting_presenter, setting_audio, tmp_path: Path
    ):
        presenter, rec = setting_presenter
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]

        rec.dialog_results = [False]
        dialog.restore_requested.emit(str(tmp_path / "missing.db"))
        assert setting_audio.spoken == [SpeechText.SYS_RESTORE_CONFIRM]
        assert setting_audio.effects == []

        setting_audio.spoken.clear()
        invalid = tmp_path / "invalid.db"
        invalid.write_text("not a sqlite db", encoding="utf-8")
        rec.dialog_results = [True]
        dialog.restore_requested.emit(str(invalid))
        assert setting_audio.effects[-1] is SoundEffect.ERROR
        assert setting_audio.spoken == [
            SpeechText.SYS_RESTORE_CONFIRM,
            SpeechText.SYS_RESTORE_FAIL,
        ]

    def test_restore_voice_feedback_success(
        self, setting_presenter, setting_audio, tmp_path: Path, monkeypatch
    ):
        presenter, rec = setting_presenter
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]
        monkeypatch.setattr(
            presenter._backup_manager, "restore_backup", lambda path: None
        )
        rec.dialog_results = [True, False]
        dialog.restore_requested.emit(str(tmp_path / "fake.db"))
        assert setting_audio.effects[-1] is SoundEffect.SUCCESS
        assert setting_audio.spoken == [
            SpeechText.SYS_RESTORE_CONFIRM,
            SpeechText.SYS_RESTORE_SUCCESS,
        ]

    def test_restore_cancel_and_invalid_backup(
        self, setting_presenter, tmp_path: Path, inventory_factory
    ):
        presenter, rec = setting_presenter
        inventory_factory()
        presenter.get_view().backup_path_card.clicked.emit()
        dialog = FakeBackupDialog.instances[0]

        # 取消恢复
        rec.dialog_results = [False]
        dialog.restore_requested.emit(str(tmp_path / "missing.db"))
        assert rec.error_dialogs == []

        # 无效备份文件
        invalid = tmp_path / "invalid.db"
        invalid.write_text("not a sqlite db", encoding="utf-8")
        rec.dialog_results = [True]
        dialog.restore_requested.emit(str(invalid))
        assert rec.error_dialogs and rec.error_dialogs[-1][0] == "恢复失败"
        assert "恢复失败" in dialog.status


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
        # 默认关闭自动打开文件夹
        assert opened_paths == []

    def test_auto_open_export_folder_setting_and_export(
        self,
        setting_presenter,
        tmp_path: Path,
        inventory_factory,
        opened_paths,
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        assert cfg.get(cfg.auto_open_export_folder) is False
        view.auto_open_export_folder_card.setChecked(True)
        assert cfg.get(cfg.auto_open_export_folder) is True

        inventory_factory()
        target = tmp_path / "export_auto" / "db.xlsx"
        target.parent.mkdir()
        FakeFileDialog.save_result = (str(target), "Excel Files (*.xlsx)")
        view.export_database_card.clicked.emit()
        assert rec.has_infobar("success", "导出成功", f"数据库已经导出到{target}")
        assert opened_paths == [str(target.parent)]

        view.auto_open_export_folder_card.setChecked(False)
        assert cfg.get(cfg.auto_open_export_folder) is False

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
        assert list(
            Path(cfg.get(cfg.backup_path)).glob("SimpleWMS_backup_*_before_import.db")
        )

    def test_export_database_voice_start_and_fail(
        self,
        setting_presenter,
        setting_audio,
        tmp_path: Path,
        inventory_factory,
        opened_paths,
        monkeypatch,
    ):
        presenter, _ = setting_presenter
        view = presenter.get_view()
        inventory_factory()
        target = tmp_path / "export" / "db.xlsx"
        target.parent.mkdir()
        FakeFileDialog.save_result = (str(target), "Excel Files (*.xlsx)")
        view.export_database_card.clicked.emit()
        assert setting_audio.effects[-1] is SoundEffect.SUCCESS
        assert setting_audio.spoken == [
            SpeechText.SYS_DB_EXPORT_START,
            SpeechText.SYS_DB_EXPORT_SUCCESS,
        ]

        setting_audio.effects.clear()
        setting_audio.spoken.clear()

        def fail_export(_path):
            raise RuntimeError("磁盘已满")

        monkeypatch.setattr(presenter.get_model(), "export_database", fail_export)
        view.export_database_card.clicked.emit()
        assert setting_audio.effects[-1] is SoundEffect.ERROR
        assert setting_audio.spoken == [
            SpeechText.SYS_DB_EXPORT_START,
            SpeechText.SYS_DB_EXPORT_FAIL,
        ]

    def test_import_database_voice_confirm_start_success_and_fail(
        self,
        setting_presenter,
        setting_audio,
        tmp_path: Path,
        inventory_factory,
        monkeypatch,
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        inventory_factory()
        path = tmp_path / "import.xlsx"
        path.write_bytes(b"placeholder")
        FakeFileDialog.open_result = (str(path), "Excel Files (*.xlsx)")

        rec.dialog_result = False
        view.import_database_card.clicked.emit()
        assert setting_audio.spoken == [SpeechText.SYS_DB_IMPORT_CONFIRM]
        assert setting_audio.effects == []

        setting_audio.spoken.clear()
        setting_audio.effects.clear()
        monkeypatch.setattr(
            presenter.get_model(),
            "import_database",
            lambda _path, clear_existing=False: None,
        )
        rec.dialog_result = True
        view.import_database_card.clicked.emit()
        assert setting_audio.effects[-1] is SoundEffect.SUCCESS
        assert setting_audio.spoken == [
            SpeechText.SYS_DB_IMPORT_CONFIRM,
            SpeechText.SYS_DB_IMPORT_START,
            SpeechText.SYS_DB_IMPORT_SUCCESS,
        ]

        setting_audio.spoken.clear()
        setting_audio.effects.clear()

        def fail_import(_path, clear_existing=False):
            raise RuntimeError("导入数据损坏")

        monkeypatch.setattr(presenter.get_model(), "import_database", fail_import)
        rec.dialog_result = True
        view.import_database_card.clicked.emit()
        assert setting_audio.effects[-1] is SoundEffect.ERROR
        assert setting_audio.spoken == [
            SpeechText.SYS_DB_IMPORT_CONFIRM,
            SpeechText.SYS_DB_IMPORT_START,
            SpeechText.SYS_DB_IMPORT_FAIL,
        ]

    def test_getters(self, setting_presenter):
        presenter, _ = setting_presenter
        assert presenter.get_view() is not None
        assert presenter.get_model() is not None


class TestSettingPresenterBackgroundFailures:
    def test_export_database_failure_shows_error_dialog(
        self, setting_presenter, monkeypatch
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        FakeFileDialog.save_result = ("C:/tmp/out.xlsx", "Excel Files (*.xlsx)")

        def fail_export(_path):
            raise RuntimeError("磁盘已满")

        monkeypatch.setattr(presenter.get_model(), "export_database", fail_export)
        view.export_database_card.clicked.emit()
        assert rec.error_dialogs
        assert rec.error_dialogs[-1][0] == "导出失败"
        assert "磁盘已满" in rec.error_dialogs[-1][1]

    def test_import_database_failure_shows_error_dialog(
        self, setting_presenter, monkeypatch, tmp_path: Path
    ):
        presenter, rec = setting_presenter
        view = presenter.get_view()
        path = tmp_path / "import.xlsx"
        path.write_bytes(b"placeholder")
        FakeFileDialog.open_result = (str(path), "Excel Files (*.xlsx)")
        rec.dialog_result = True

        def fail_import(_path, clear_existing=False):
            raise RuntimeError("导入数据损坏")

        monkeypatch.setattr(presenter.get_model(), "import_database", fail_import)
        view.import_database_card.clicked.emit()
        assert rec.error_dialogs
        assert rec.error_dialogs[-1][0] == "导入失败"
        assert "导入数据损坏" in rec.error_dialogs[-1][1]
