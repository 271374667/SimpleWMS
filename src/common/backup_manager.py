"""数据库备份与恢复管理。"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

import loguru

from src.config import cfg
from src.core import constant
from src.core.value_object import BackupInfo


class BackupError(RuntimeError):
    """备份或恢复过程中的可预期错误。"""


class BackupManager:
    """管理 SQLite 数据库的在线备份、查询、清理与恢复。

    默认使用 ``constant.DATABASE_FILE`` 作为数据库路径、``cfg.backup_path`` 作为备份目录，
    也可通过构造函数显式传入路径以便测试。

    Attributes:
        REASON_LABELS: 备份原因标识到中文名称的映射。
    """

    REASON_LABELS: dict[str, str] = {
        "manual": "手动备份",
        "auto": "启动自动备份",
        "before_import": "导入前自动备份",
        "before_restore": "恢复前自动备份",
        "before_migrate": "数据库升级前自动备份",
        "before_update": "应用更新前自动备份",
    }
    _FILENAME_PATTERN: re.Pattern[str] = re.compile(
        r"^SimpleWMS_backup_(\d{8})_(\d{6})_(.+?)(?:_\d+)?\.db$"
    )

    def __init__(
        self,
        database_file: Path | None = None,
        backup_dir: Path | None = None,
    ) -> None:
        self._database_file_override = database_file
        self._backup_dir_override = backup_dir

    @property
    def database_file(self) -> Path:
        """被备份/恢复的数据库文件路径。"""
        return self._database_file_override or constant.DATABASE_FILE

    @property
    def backup_dir(self) -> Path:
        """备份文件所在目录。"""
        if self._backup_dir_override is not None:
            return self._backup_dir_override
        return Path(cfg.get(cfg.backup_path))

    @classmethod
    def reason_label(cls, reason: str) -> str:
        """返回备份原因的中文展示名称。"""
        return cls.REASON_LABELS.get(reason, reason)

    def ensure_backup_dir(self) -> Path:
        """确保备份目录存在并返回该目录。"""
        directory = self.backup_dir
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def create_backup(self, reason: str = "manual") -> BackupInfo:
        """使用 SQLite 在线备份 API 创建一份数据库备份。

        Args:
            reason: 备份原因标识。

        Returns:
            新建备份的展示信息。

        Raises:
            BackupError: 数据库不存在或备份写入失败。
        """
        source_path = self.database_file
        if not source_path.exists():
            raise BackupError(f"数据库文件不存在，无法备份：{source_path}")

        backup_dir = self.ensure_backup_dir()
        now = datetime.now().replace(microsecond=0)
        base_name = f"SimpleWMS_backup_{now:%Y%m%d_%H%M%S}_{reason}"
        dest_path = backup_dir / f"{base_name}.db"
        counter = 1
        while dest_path.exists():
            dest_path = backup_dir / f"{base_name}_{counter}.db"
            counter += 1

        source_conn: sqlite3.Connection | None = None
        dest_conn: sqlite3.Connection | None = None
        try:
            source_conn = sqlite3.connect(str(source_path), timeout=10)
            dest_conn = sqlite3.connect(str(dest_path))
            with dest_conn:
                source_conn.backup(dest_conn)
        except Exception as error:
            if dest_conn is not None:
                dest_conn.close()
                dest_conn = None
            dest_path.unlink(missing_ok=True)
            raise BackupError(f"创建备份失败：{error}") from error
        finally:
            if dest_conn is not None:
                dest_conn.close()
            if source_conn is not None:
                source_conn.close()

        loguru.logger.success(f"已创建数据库备份：{dest_path}")
        self.prune_old_backups()
        return BackupInfo(
            path=dest_path,
            created_at=now,
            size_bytes=dest_path.stat().st_size,
            reason=reason,
        )

    def list_backups(self) -> list[BackupInfo]:
        """列出备份目录内所有符合命名规则的备份，按时间倒序排列。"""
        directory = self.backup_dir
        if not directory.exists():
            return []

        backups: list[BackupInfo] = []
        for file_path in directory.glob("*.db"):
            if not file_path.is_file():
                continue
            match = self._FILENAME_PATTERN.match(file_path.name)
            if match is None:
                continue
            try:
                created_at = datetime.strptime(
                    f"{match.group(1)}_{match.group(2)}", "%Y%m%d_%H%M%S"
                )
                size_bytes = file_path.stat().st_size
            except (ValueError, OSError) as error:
                loguru.logger.warning(f"忽略无法解析的备份文件 {file_path}：{error}")
                continue
            backups.append(
                BackupInfo(
                    path=file_path,
                    created_at=created_at,
                    size_bytes=size_bytes,
                    reason=match.group(3),
                )
            )
        backups.sort(key=lambda info: (info.created_at, info.path.name), reverse=True)
        return backups

    def prune_old_backups(self, keep: int | None = None) -> None:
        """按保留份数删除最旧的备份文件。

        Args:
            keep: 保留的最新备份数量；默认读取 ``cfg.backup_retention_count``。
        """
        keep_count = int(
            keep if keep is not None else cfg.get(cfg.backup_retention_count)
        )
        if keep_count < 1:
            return
        backups = self.list_backups()
        for expired in backups[keep_count:]:
            try:
                expired.path.unlink()
                loguru.logger.info(f"已清理过期备份：{expired.path}")
            except OSError as error:
                loguru.logger.warning(f"清理过期备份失败 {expired.path}：{error}")

    def create_auto_backup_if_needed(self) -> BackupInfo | None:
        """在启用自动备份且今天尚无自动备份时创建一份启动备份。

        Returns:
            新建的备份信息；不需要或数据库尚不存在时返回 None。
        """
        if not bool(cfg.get(cfg.backup_auto_enabled)):
            return None
        if not self.database_file.exists():
            return None
        today = date.today()
        for info in self.list_backups():
            if info.reason == "auto" and info.created_at.date() == today:
                return None
        return self.create_backup("auto")

    def restore_backup(self, backup_path: Path) -> BackupInfo:
        """使用指定备份覆盖当前数据库。

        恢复前会校验备份完整性并自动备份当前数据库，随后关闭数据库连接、
        原子替换数据库文件。恢复失败时当前数据库保持不变。

        Args:
            backup_path: 要恢复的备份文件路径。

        Returns:
            恢复前自动生成的当前数据库备份信息；当前库不存在时返回该备份自身的描述。

        Raises:
            BackupError: 备份文件无效、恢复前备份失败或替换失败。
        """
        backup_path = Path(backup_path)
        if not backup_path.exists():
            raise BackupError(f"备份文件不存在：{backup_path}")
        self._validate_backup(backup_path)

        database_file = self.database_file
        pre_restore: BackupInfo | None = None
        if database_file.exists():
            pre_restore = self.create_backup("before_restore")

        self._close_database_connections()
        temp_path = database_file.with_name(database_file.name + ".restore.tmp")
        try:
            database_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup_path, temp_path)
            os.replace(temp_path, database_file)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(f"{database_file}{suffix}")
                sidecar.unlink(missing_ok=True)
        except Exception as error:
            temp_path.unlink(missing_ok=True)
            raise BackupError(f"恢复备份失败：{error}") from error

        loguru.logger.success(f"已从备份恢复数据库：{backup_path}")
        if pre_restore is not None:
            return pre_restore
        stat = backup_path.stat()
        return BackupInfo(
            path=backup_path,
            created_at=datetime.fromtimestamp(stat.st_mtime),
            size_bytes=stat.st_size,
            reason="restore_source",
        )

    def _validate_backup(self, backup_path: Path) -> None:
        """校验备份文件是包含预期表的完整 SQLite 数据库。"""
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(str(backup_path))
            result = conn.execute("PRAGMA integrity_check").fetchone()
            if result is None or result[0] != "ok":
                raise BackupError(f"备份文件完整性校验失败：{result}")
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            missing = {"inventory", "batch", "wave"} - tables
            if missing:
                raise BackupError(
                    "所选的备份文件不是有效的 SimpleWMS 数据库，缺少数据表："
                    + "、".join(sorted(missing))
                )
            self._validate_backup_schema_version(conn)
        except BackupError:
            raise
        except sqlite3.DatabaseError as error:
            raise BackupError(
                f"所选的备份文件不是有效的 SQLite 数据库：{error}"
            ) from error
        finally:
            if conn is not None:
                conn.close()

    @staticmethod
    def _validate_backup_schema_version(conn: sqlite3.Connection) -> None:
        """校验备份数据库的结构版本不高于当前软件支持版本。

        Args:
            conn: 已打开的备份文件连接。

        Raises:
            BackupError: 备份结构版本高于当前软件支持的最高版本。
        """
        try:
            row = conn.execute(
                "SELECT version FROM schema_version WHERE id = 1"
            ).fetchone()
        except sqlite3.OperationalError:
            return
        if row is None:
            return
        from src.common.database.migrate.schema_version import CURRENT_SCHEMA_VERSION

        version = row[0]
        if isinstance(version, int) and version > CURRENT_SCHEMA_VERSION:
            raise BackupError(
                f"该备份来自更新版本的软件（数据库结构版本 v{version}），"
                f"当前软件仅支持到 v{CURRENT_SCHEMA_VERSION}，无法恢复。"
            )

    @staticmethod
    def _close_database_connections() -> None:
        """关闭并释放当前进程持有的数据库会话与连接池。"""
        from src.common import database as database_module

        try:
            database_module.Session.rollback()
            database_module.Session.close()
            database_module.Session.expunge_all()
        except Exception as error:
            loguru.logger.warning(f"关闭数据库会话时出现异常：{error}")
        try:
            database_module.engine.dispose()
        except Exception as error:
            loguru.logger.warning(f"释放数据库连接池时出现异常：{error}")
