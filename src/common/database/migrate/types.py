"""数据库结构迁移使用的不变数据类与协议。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol


MigrationStage = Literal["detect", "backup", "migrate", "verify", "finish"]
MigrationStatus = Literal["created", "up_to_date", "migrated"]


@dataclass(frozen=True)
class PendingStep:
    """一条待执行的版本迁移步骤信息。

    Attributes:
        from_version: 起始结构版本。
        to_version: 目标结构版本。
        description: 迁移脚本的中文说明。
    """

    from_version: int
    to_version: int
    description: str


@dataclass(frozen=True)
class SchemaState:
    """数据库结构版本检查结果。

    Attributes:
        database_file: 被检查的数据库文件路径。
        exists: 数据库文件是否存在。
        has_business_tables: 是否已经存在业务表。
        is_legacy: 是否为缺少版本表的旧版数据库。
        current_version: 当前结构版本；全新库或未初始化时为 None。
        target_version: 当前软件支持的数据库结构版本。
        pending: 仍需执行的迁移步骤。
    """

    database_file: Path
    exists: bool
    has_business_tables: bool
    is_legacy: bool
    current_version: int | None
    target_version: int
    pending: tuple[PendingStep, ...]

    @property
    def needs_initialization(self) -> bool:
        """是否需要创建全新数据库结构。"""
        return not self.has_business_tables

    @property
    def is_up_to_date(self) -> bool:
        """是否已经是最新结构版本且无需迁移。"""
        return (
            self.has_business_tables
            and self.current_version == self.target_version
            and not self.pending
        )


@dataclass(frozen=True)
class MigrationProgress:
    """迁移过程中回调给界面的进度事件。

    Attributes:
        stage: 当前阶段。
        step_index: 当前步骤序号（从 0 开始）。
        step_total: 总步骤数。
        from_version: 当前步骤起始版本。
        to_version: 当前步骤目标版本。
        message: 展示给用户的中文阶段文案。
        backup_path: 升级前备份路径，备份完成后有值。
    """

    stage: MigrationStage
    step_index: int
    step_total: int
    from_version: int | None
    to_version: int
    message: str
    backup_path: Path | None = None


@dataclass(frozen=True)
class MigrationResult:
    """一次迁移/初始化操作的结果。

    Attributes:
        status: 操作结果状态。
        previous_version: 操作前的结构版本；全新库为 None。
        current_version: 操作后的结构版本。
        applied: 已执行的目标版本号列表。
        backup_path: 升级前备份路径；无需备份时为 None。
        duration_ms: 总耗时（毫秒）。
    """

    status: MigrationStatus
    previous_version: int | None
    current_version: int
    applied: tuple[int, ...]
    backup_path: Path | None
    duration_ms: int


@dataclass(frozen=True)
class MigrationRecord:
    """一条已成功执行的迁移历史记录。

    Attributes:
        from_version: 起始结构版本。
        to_version: 目标结构版本。
        description: 迁移说明。
        applied_at: 执行时间文本。
        app_version: 执行迁移时的软件版本。
        duration_ms: 单步耗时（毫秒）。
        backup_path: 该次迁移使用的升级前备份路径文本。
    """

    from_version: int
    to_version: int
    description: str
    applied_at: str
    app_version: str
    duration_ms: int
    backup_path: str | None


class BackupProvider(Protocol):
    """升级前备份提供者协议。"""

    def create_backup(self) -> Path:
        """创建升级前备份并返回备份文件路径。"""
        ...


ProgressCallback = Callable[[MigrationProgress], None]
