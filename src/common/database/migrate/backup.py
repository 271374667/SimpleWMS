"""升级前备份适配器。"""

from __future__ import annotations

from pathlib import Path

from src.common.backup_manager import BackupManager


class MigrationBackup:
    """使用 BackupManager 创建升级前数据库备份。

    Attributes:
        _backup_manager: 备份管理器实例。
    """

    def __init__(self, backup_manager: BackupManager | None = None) -> None:
        self._backup_manager = backup_manager or BackupManager()

    def create_backup(self) -> Path:
        """创建 reason 为 ``before_migrate`` 的数据库备份。

        Returns:
            新建备份文件的路径。
        """
        return self._backup_manager.create_backup("before_migrate").path
