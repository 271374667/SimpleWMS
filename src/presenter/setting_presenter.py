import os
from pathlib import Path

import loguru
from PySide6.QtWidgets import QApplication, QFileDialog
from qthreadwithreturn import QThreadWithReturn

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.common.backup_manager import BackupError, BackupManager
from src.component.email_setting_component import EmailSettingComponent
from src.component.user_manager_component import UserManagerComponent
from src.config import cfg
from src.model.migration_model import MigrationModel
from src.model.setting_model import SettingModel
from src.presenter.update_presenter import UpdatePresenter
from src.utils.app_restarter import AppRestarter
from src.utils.audio_service import AudioService
from src.utils.background_task_control import BackgroundTaskControl
from src.utils.export_folder_opener import ExportFolderOpener
from src.view.backup_dialog import BackupDialog
from src.view.schema_info_dialog import SchemaInfoDialog
from src.view.setting_view import SettingView


class SettingPresenter:
    def __init__(self, operator: str = "系统"):
        self._view = SettingView()
        self._model = SettingModel(operator=operator)
        self._migration_model = MigrationModel()
        self._backup_manager = BackupManager()
        self._backup_dialog: BackupDialog | None = None
        self._user_manager_component = UserManagerComponent()
        self._update_presenter = UpdatePresenter()
        self._run_in_thread: QThreadWithReturn | None = None
        self._connect_singal()
        self._refresh_schema_version_card()
        self._view.set_audio_output_devices(AudioService.list_audio_output_devices())
        self._view.set_audio_output_device(str(cfg.get(cfg.audio_output_device) or ""))
        if AudioService.instance().is_audio_device_missing:
            self._view.set_audio_settings_enabled(False)

    def get_view(self) -> SettingView:
        return self._view

    def get_model(self) -> SettingModel:
        return self._model

    def has_running_background_tasks(self) -> bool:
        """判断数据库导入导出或更新检查后台任务是否仍在运行。"""
        return (
            BackgroundTaskControl.is_running(self._run_in_thread)
            or self._update_presenter.has_running_background_tasks()
        )

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止设置页与更新检查后台任务。"""
        BackgroundTaskControl.stop(self._run_in_thread)
        self._update_presenter.shutdown_background_tasks()

    def _refresh_schema_version_card(self) -> None:
        """读取数据库结构状态并刷新设置页卡片文案。"""
        try:
            info = self._migration_model.get_status()
        except Exception as error:
            loguru.logger.error(f"读取数据库结构版本失败：{error}")
            self._view.set_schema_version_info(f"读取失败：{error}")
            return
        current = (
            "未初始化"
            if info.current_version is None
            else f"v{info.current_version}"
        )
        if info.is_legacy:
            state = f"{current}（旧版，待升级到 v{info.target_version}）"
        elif info.is_up_to_date:
            state = f"v{info.target_version}（最新）"
        else:
            state = f"{current} → v{info.target_version}（待升级）"
        last_upgrade = info.history[-1].applied_at if info.history else "无"
        self._view.set_schema_version_info(f"{state} · 最近升级：{last_upgrade}")

    def _schema_version_card_clicked(self) -> None:
        """打开数据库结构版本与迁移历史弹窗。"""
        try:
            info = self._migration_model.get_status()
        except Exception as error:
            loguru.logger.error(f"读取数据库结构历史失败：{error}")
            self.get_view().show_error_dialog(
                "读取失败", f"无法读取数据库结构版本信息：{error}"
            )
            return
        dialog = SchemaInfoDialog(info, self.get_view())
        dialog.open_backup_button.clicked.connect(
            lambda: self._open_schema_backup_folder(dialog)
        )
        dialog.exec()

    def _open_schema_backup_folder(self, dialog: SchemaInfoDialog) -> None:
        """从结构版本弹窗打开备份目录。"""
        try:
            directory = self._backup_manager.ensure_backup_dir()
            os.startfile(directory)
        except Exception as error:
            loguru.logger.error(f"打开备份目录失败：{error}")
            self.get_view().show_error_dialog("打开失败", f"无法打开备份目录：{error}")

    def _backup_path_card_clicked(self) -> None:
        """打开备份与恢复管理弹窗。"""
        dialog = BackupDialog(self.get_view())
        self._backup_dialog = dialog
        self._populate_backup_dialog(dialog)

        dialog.backup_now_requested.connect(lambda: self._backup_now_clicked(dialog))
        dialog.restore_requested.connect(
            lambda path: self._restore_backup_clicked(dialog, Path(path))
        )
        dialog.change_path_requested.connect(
            lambda: self._change_backup_path_clicked(dialog)
        )
        dialog.open_folder_requested.connect(
            lambda: self._open_backup_folder_clicked(dialog)
        )
        dialog.auto_backup_changed.connect(self._backup_auto_changed)
        dialog.retention_changed.connect(self._backup_retention_changed)

        try:
            dialog.exec()
        finally:
            self._backup_dialog = None

    def _populate_backup_dialog(self, dialog: BackupDialog) -> None:
        """用当前配置与备份列表初始化弹窗内容。"""
        dialog.set_backup_path(str(Path(cfg.get(cfg.backup_path))))
        dialog.set_auto_enabled(bool(cfg.get(cfg.backup_auto_enabled)))
        dialog.set_retention(int(cfg.get(cfg.backup_retention_count)))
        self._refresh_backup_list(dialog)

    def _refresh_backup_list(
        self, dialog: BackupDialog, status: str | None = None
    ) -> None:
        """刷新弹窗中的备份列表与状态文字。"""
        try:
            backups = self._backup_manager.list_backups()
        except Exception as error:
            loguru.logger.error(f"读取备份列表失败：{error}")
            backups = []
            dialog.set_status(f"读取备份列表失败：{error}")
        else:
            if status is not None:
                dialog.set_status(status)
        dialog.set_backups(backups)

    def _change_backup_path_clicked(self, dialog: BackupDialog) -> None:
        """在弹窗中修改备份目录。"""
        if path := QFileDialog.getExistingDirectory(dialog, "选择一个文件夹来保存备份"):
            storage_path = str(cfg.get(cfg.storage_path))
            retrieval_path = str(cfg.get(cfg.retrieval_path))
            if cfg.paths_overlap(path, storage_path) or cfg.paths_overlap(
                path, retrieval_path
            ):
                loguru.logger.warning(f"备份路径与导出路径冲突：{path}")
                dialog.set_status("备份路径不能与入库/出库文件保存路径相同或互相包含")
                return
            self.get_model().set_backup_path(path)
            self.get_view().backup_path_card.setContent(path)
            dialog.set_backup_path(path)
            self._refresh_backup_list(dialog, f"备份路径已设置为：{path}")

    def _backup_now_clicked(self, dialog: BackupDialog) -> None:
        """立即创建一份手动备份。"""
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_BACKUP_SUCCESS)
        audio.prefetch(SpeechText.SYS_BACKUP_FAIL)
        dialog.set_busy(True)
        dialog.set_status("正在备份……")
        try:
            info = self._backup_manager.create_backup("manual")
        except BackupError as error:
            loguru.logger.error(f"手动备份失败：{error}")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_BACKUP_FAIL)
            dialog.set_busy(False)
            dialog.set_status(f"备份失败：{error}")
            self.get_view().show_error_dialog("备份失败", str(error))
            return
        except Exception as error:
            loguru.logger.exception("手动备份发生未预期错误")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_BACKUP_FAIL)
            dialog.set_busy(False)
            dialog.set_status(f"备份失败：{error}")
            self.get_view().show_error_dialog("备份失败", f"备份失败：{error}")
            return
        dialog.set_busy(False)
        audio.play_effect(SoundEffect.SUCCESS)
        audio.speak(SpeechText.SYS_BACKUP_SUCCESS)
        self._refresh_backup_list(dialog, f"备份成功：{info.name}")

    def _restore_backup_clicked(self, dialog: BackupDialog, backup_path: Path) -> None:
        """恢复用户选中的备份，成功后允许立即重启应用。"""
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_RESTORE_CONFIRM)
        audio.prefetch(SpeechText.SYS_RESTORE_SUCCESS)
        audio.prefetch(SpeechText.SYS_RESTORE_FAIL)
        audio.speak(SpeechText.SYS_RESTORE_CONFIRM)
        confirmed = self.get_view().show_mask_dialog(
            "确认恢复备份",
            "恢复会用所选备份覆盖当前数据库，当前数据将回到该备份的时间点。"
            "恢复前会自动备份当前数据库。\n"
            "如果所选备份来自旧版数据库，重启软件时会自动升级数据库结构并再次备份。\n"
            f"所选备份：{backup_path.name}\n是否继续？",
        )
        if not confirmed:
            return

        dialog.set_busy(True)
        dialog.set_status("正在恢复备份……")
        try:
            self._backup_manager.restore_backup(backup_path)
        except BackupError as error:
            loguru.logger.error(f"恢复备份失败：{error}")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_RESTORE_FAIL)
            dialog.set_busy(False)
            dialog.set_status(f"恢复失败：{error}")
            self.get_view().show_error_dialog("恢复失败", str(error))
            return
        except Exception as error:
            loguru.logger.exception("恢复备份发生未预期错误")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_RESTORE_FAIL)
            dialog.set_busy(False)
            dialog.set_status(f"恢复失败：{error}")
            self.get_view().show_error_dialog("恢复失败", f"恢复失败：{error}")
            return

        dialog.set_busy(False)
        audio.play_effect(SoundEffect.SUCCESS)
        audio.speak(SpeechText.SYS_RESTORE_SUCCESS)
        self._refresh_backup_list(
            dialog, f"恢复成功：{backup_path.name}。建议立即重启软件使数据生效。"
        )
        should_restart = self.get_view().show_mask_dialog(
            "恢复成功",
            "数据库已经恢复到所选备份。需要重启软件后生效，是否立即重启？",
        )
        if not should_restart:
            dialog.set_status("恢复成功，请稍后手动关闭并重新打开软件使其生效。")
            return
        if AppRestarter.restart():
            app = QApplication.instance()
            if app is not None:
                app.quit()
        else:
            self.get_view().show_error_dialog(
                "重启失败", "无法自动重启软件，请手动关闭并重新打开 SimpleWMS。"
            )

    def _open_backup_folder_clicked(self, dialog: BackupDialog) -> None:
        """打开备份目录。"""
        try:
            directory = self._backup_manager.ensure_backup_dir()
            os.startfile(directory)
            dialog.set_status(f"已打开备份目录：{directory}")
        except Exception as error:
            loguru.logger.error(f"打开备份目录失败：{error}")
            dialog.set_status(f"打开备份目录失败：{error}")
            self.get_view().show_error_dialog("打开失败", f"无法打开备份目录：{error}")

    def _backup_auto_changed(self, enabled: bool) -> None:
        """保存自动备份开关配置。"""
        self.get_model().set_backup_auto_enabled(enabled)

    def _backup_retention_changed(self, count: int) -> None:
        """保存备份保留份数配置。"""
        self.get_model().set_backup_retention_count(count)

    def _retrieval_path_card_clicked(self) -> None:
        if path := QFileDialog.getExistingDirectory(
            self.get_view(), "选择一个文件夹来保存出库的excel文件"
        ):
            backup_path = str(cfg.get(cfg.backup_path))
            if cfg.paths_overlap(path, backup_path):
                self.get_view().show_error_infobar(
                    "路径冲突",
                    f"出库文件保存路径不能与备份路径相同或互相包含：{backup_path}",
                )
                return
            self.get_view().retrieval_path_card.setContent(path)
            self.get_model().set_retrieval_path(path)
            self.get_view().show_success_infobar(
                "设置成功", f"出库文件保存路径已经设置为{path}", duration=5000
            )

    def _storage_path_card_clicked(self) -> None:
        if path := QFileDialog.getExistingDirectory(
            self.get_view(), "选择一个文件夹来保存入库的excel文件"
        ):
            backup_path = str(cfg.get(cfg.backup_path))
            if cfg.paths_overlap(path, backup_path):
                self.get_view().show_error_infobar(
                    "路径冲突",
                    f"入库文件保存路径不能与备份路径相同或互相包含：{backup_path}",
                )
                return
            self.get_view().storage_path_card.setContent(path)
            self.get_model().set_storage_path(path)
            self.get_view().show_success_infobar(
                "设置成功", f"入库文件保存路径已经设置为{path}", duration=5000
            )

    def _auto_open_export_folder_changed(self, enabled: bool) -> None:
        """保存导出成功后是否自动打开所在文件夹的配置。"""
        self.get_model().set_auto_open_export_folder(enabled)

    def _log_rotation_days_card_value_changed(self, value: int) -> None:
        self.get_model().set_log_rotation_days(value)

    def _log_retention_days_card_value_changed(self, value: int) -> None:
        self.get_model().set_log_retention_days(value)

    def _sound_enabled_card_checked_changed(self, enabled: bool) -> None:
        self.get_model().set_sound_enabled(enabled)
        AudioService.instance().reload_settings()

    def _voice_enabled_card_checked_changed(self, enabled: bool) -> None:
        self.get_model().set_voice_enabled(enabled)
        AudioService.instance().reload_settings()

    def _sound_volume_card_value_changed(self, value: int) -> None:
        self.get_model().set_sound_volume(value)
        AudioService.instance().reload_settings()

    def _voice_volume_card_value_changed(self, value: int) -> None:
        self.get_model().set_voice_volume(value)
        AudioService.instance().reload_settings()

    def _audio_output_device_changed(self, index: int) -> None:
        """保存用户选择的音频输出设备并立即应用。"""
        device_id = self.get_view().get_audio_output_device()
        self.get_model().set_audio_output_device(device_id)
        AudioService.instance().reload_settings()

    def _voice_test_card_clicked(self) -> None:
        AudioService.instance().test_voice()

    def _check_update_card_clicked(self) -> None:
        """打开检查更新弹窗并开始检查。"""
        self._update_presenter.open(self.get_view())

    def _email_setting_component_clicked(self) -> None:
        email_setting_window = EmailSettingComponent(self.get_view())
        if not email_setting_window.exec():
            return

        account = email_setting_window.email_account.text()
        secret_key = email_setting_window.email_secret_key.text()
        self.get_model().set_email_account(account)
        self.get_model().set_email_secret_key(secret_key)
        loguru.logger.info(f"设置邮箱账号为{account}")

        self.get_view().show_success_infobar("设置成功", "邮箱设置成功", duration=5000)

    def _export_database_card_clicked(self) -> None:
        path = QFileDialog.getSaveFileName(
            self.get_view(), "导出数据库", "", "Excel Files (*.xlsx)"
        )[0]
        if not path:
            self.get_view().show_info_infobar(
                "导出取消", "您没有选择任何路径,已经取消导出数据库", duration=5000
            )
            return

        self.get_view().show_state_tooltip("导出数据库中……", f"正在导出数据到{path}")
        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_DB_EXPORT_SUCCESS)
        audio.prefetch(SpeechText.SYS_DB_EXPORT_FAIL)
        audio.speak(SpeechText.SYS_DB_EXPORT_START)

        def run():
            self.get_model().export_database(Path(path))

        def finished():
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(SpeechText.SYS_DB_EXPORT_SUCCESS)
            self.get_view().finish_state_tooltip()
            ExportFolderOpener.open_if_enabled(
                Path(path), bool(cfg.get(cfg.auto_open_export_folder))
            )
            self.get_view().show_success_infobar(
                "导出成功", f"数据库已经导出到{path}", duration=5000
            )
            loguru.logger.success(f"导出数据库到{path}成功")

        def failed(error: Exception) -> None:
            loguru.logger.error(f"导出数据库失败:{error}")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_DB_EXPORT_FAIL)
            self.get_view().finish_state_tooltip()
            self.get_view().show_error_dialog(
                "导出失败", f"数据库没有成功导出，请检查后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finished)
        thread.add_failure_callback(failed)
        self._run_in_thread = thread
        thread.start()

    def _import_database_card_clicked(self) -> None:
        path = QFileDialog.getOpenFileName(
            self.get_view(), "导入数据库", "", "Excel Files (*.xlsx)"
        )[0]
        if not path:
            self.get_view().show_info_infobar(
                "导入取消", "您没有选择任何文件,已经取消导入数据库", duration=5000
            )
            return

        audio = AudioService.instance()
        audio.prefetch(SpeechText.SYS_DB_IMPORT_CONFIRM)
        audio.prefetch(SpeechText.SYS_DB_IMPORT_SUCCESS)
        audio.prefetch(SpeechText.SYS_DB_IMPORT_FAIL)
        audio.speak(SpeechText.SYS_DB_IMPORT_CONFIRM)
        confirm = self.get_view().show_mask_dialog(
            "警告", "导入数据库会清空当前数据库,是否继续?"
        )
        if not confirm:
            self.get_view().show_info_infobar(
                "导入取消", "您取消了导入数据库", duration=5000
            )
            return

        self.get_view().show_state_tooltip("导入数据库中……", f"正在导入数据从{path}")
        self.get_view().get_progress_bar().setVal(0)
        audio.speak(SpeechText.SYS_DB_IMPORT_START)

        def run():
            # 导入会清空当前数据库，先自动生成一份导入前快照以便回退
            self._backup_manager.create_backup("before_import")
            self.get_model().import_database(Path(path), clear_existing=True)

        def finished():
            audio.play_effect(SoundEffect.SUCCESS)
            audio.speak(SpeechText.SYS_DB_IMPORT_SUCCESS)
            self.get_view().finish_state_tooltip()
            self.get_view().show_success_infobar(
                "导入成功", f"数据库已经导入从{path}", duration=5000
            )
            loguru.logger.success(f"导入数据库从{path}成功")
            self.get_view().get_progress_bar().setVal(100)

        def failed(error: Exception) -> None:
            loguru.logger.error(f"导入数据库失败:{error}")
            audio.play_effect(SoundEffect.ERROR)
            audio.speak(SpeechText.SYS_DB_IMPORT_FAIL)
            self.get_view().finish_state_tooltip()
            self.get_view().show_error_dialog(
                "导入失败",
                f"导入没有完成，数据库已回滚到导入前的状态。\n原因：{error}",
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finished)
        thread.add_failure_callback(failed)
        self._run_in_thread = thread
        thread.start()

    def _connect_singal(self) -> None:
        ui = self.get_view()
        ui.backup_path_card.clicked.connect(self._backup_path_card_clicked)
        ui.retrieval_path_card.clicked.connect(self._retrieval_path_card_clicked)
        ui.storage_path_card.clicked.connect(self._storage_path_card_clicked)
        ui.auto_open_export_folder_card.checkedChanged.connect(
            self._auto_open_export_folder_changed
        )
        ui.schema_version_card.clicked.connect(self._schema_version_card_clicked)
        ui.log_rotation_days_card.valueChanged.connect(
            self._log_rotation_days_card_value_changed
        )
        ui.log_retention_days_card.valueChanged.connect(
            self._log_retention_days_card_value_changed
        )
        ui.sound_enabled_card.checkedChanged.connect(
            self._sound_enabled_card_checked_changed
        )
        ui.voice_enabled_card.checkedChanged.connect(
            self._voice_enabled_card_checked_changed
        )
        ui.sound_volume_card.valueChanged.connect(self._sound_volume_card_value_changed)
        ui.voice_volume_card.valueChanged.connect(self._voice_volume_card_value_changed)
        ui.audio_device_combo.currentIndexChanged.connect(
            self._audio_output_device_changed
        )
        ui.voice_test_card.clicked.connect(self._voice_test_card_clicked)
        ui.check_update_card.clicked.connect(self._check_update_card_clicked)
        ui.email_account_card.clicked.connect(
            lambda: self._email_setting_component_clicked()
        )
        ui.export_database_card.clicked.connect(self._export_database_card_clicked)
        ui.import_database_card.clicked.connect(self._import_database_card_clicked)

        ui.user_manager_card.clicked.connect(self._user_manager_component.show)

        # 绑定一下进度条信号
        self.get_model().get_progress_signal().connect(ui.get_progress_bar().setVal)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    w = SettingPresenter().get_view()
    w.show()
    app.exec()
