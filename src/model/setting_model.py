from pathlib import Path
from typing import List

import loguru
import polars as pl
from PySide6.QtCore import Signal

from src.common.database.controller.setting_controller import SettingController
from src.config import cfg
from src.core.dict_typing import AllInventoryDict


class SettingModel:
    def __init__(self, operator: str = "导入"):
        self._cfg = cfg
        self._operator = operator
        self._setting_controller = SettingController()

    def get_progress_signal(self) -> Signal:
        return self._setting_controller.import_database_progress

    def set_backup_path(self, path: str) -> None:
        self._cfg.set(cfg.backup_path, path)

    def set_backup_auto_enabled(self, enabled: bool) -> None:
        """设置启动时是否自动备份。"""
        self._cfg.set(cfg.backup_auto_enabled, enabled)

    def set_backup_retention_count(self, count: int) -> None:
        """设置备份保留份数。"""
        self._cfg.set(cfg.backup_retention_count, count)

    def set_retrieval_path(self, path: str) -> None:
        self._cfg.set(cfg.retrieval_path, path)

    def set_storage_path(self, path: str) -> None:
        self._cfg.set(cfg.storage_path, path)

    def set_auto_open_export_folder(self, enabled: bool) -> None:
        """设置导出成功后是否自动打开所在文件夹。"""
        self._cfg.set(cfg.auto_open_export_folder, enabled)

    def set_log_rotation_days(self, days: int) -> None:
        self._cfg.set(cfg.log_rotation_days, days)

    def set_log_retention_days(self, days: int) -> None:
        self._cfg.set(cfg.log_retention_days, days)

    def set_email_account(self, account: str) -> None:
        self._cfg.set(cfg.email_account, account)

    def set_email_secret_key(self, secret_key: str) -> None:
        self._cfg.set(cfg.email_secret_key, secret_key)

    def set_sound_enabled(self, enabled: bool) -> None:
        """设置是否启用按键音效。"""
        self._cfg.set(cfg.sound_enabled, enabled)

    def set_voice_enabled(self, enabled: bool) -> None:
        """设置是否启用语音播报。"""
        self._cfg.set(cfg.voice_enabled, enabled)

    def set_sound_volume(self, volume: int) -> None:
        """设置音效音量（0-100）。"""
        self._cfg.set(cfg.sound_volume, volume)

    def set_voice_volume(self, volume: int) -> None:
        """设置语音音量（0-100）。"""
        self._cfg.set(cfg.voice_volume, volume)

    def set_audio_output_device(self, device_id: str) -> None:
        """设置音频输出设备 id，空字符串表示系统默认。"""
        self._cfg.set(cfg.audio_output_device, device_id)

    def export_database(self, file_path: Path) -> None:
        """导出数据库"""
        data = self._setting_controller.export_database()

        df = pl.DataFrame(data)
        loguru.logger.debug(f"一共有{df.height}条数据")

        df.write_excel(file_path)
        loguru.logger.debug(f"导出数据库到{file_path}完成")

    def import_database(self, file_path: Path, clear_existing: bool = False) -> None:
        """导入数据库。

        Args:
            file_path: 待导入的 xlsx 文件路径。
            clear_existing: 是否在同一事务中清空当前数据库后再导入。
        """
        result = pl.read_excel(file_path)
        loguru.logger.debug(f"一共有{result.height}条数据")
        # 将所有的ean13从数字转换成字符串,同时使用zfill来补全到13位
        result = result.with_columns(pl.col("ean13").cast(pl.Utf8).str.zfill(13))

        # polars to_dicts() 返回的值中：空值为 None，datetime 列已为 Python datetime
        data: List[AllInventoryDict] = result.to_dicts()

        self._setting_controller.import_database(
            data, clear_existing=clear_existing, operator=self._operator
        )
        loguru.logger.debug("导入数据库完成")

    def clear_database(self) -> None:
        """清空数据库"""
        self._setting_controller.clear_database()


if __name__ == "__main__":
    s = SettingModel()
    # s.export_database(Path(r'E:\load\即将删除\文档\一些测试\新建文件夹\新建文件夹1.xlsx'))
    # s.import_database(
    #     Path(r"E:\load\即将删除\文档\一些测试\新建文件夹\新建文件夹1.xlsx")
    # )
