"""数据库结构迁移业务门面。"""

from __future__ import annotations

from src.common.database.migrate import (
    Migrate,
    MigrationProgress,
    MigrationRecord,
    MigrationResult,
    ProgressCallback,
    SchemaState,
)
from src.core.value_object import MigrationHistoryItem, MigrationStatusInfo


class MigrationModel:
    """对 Presenter 暴露数据库结构检查、迁移与历史查询。

    Attributes:
        _migrate: 数据库迁移门面实例。
    """

    def __init__(self, migrate: Migrate | None = None) -> None:
        self._migrate = migrate or Migrate()

    def inspect(self) -> SchemaState:
        """只读检查数据库当前结构状态。"""
        return self._migrate.inspect()

    def ensure_ready(
        self, progress_callback: ProgressCallback | None = None
    ) -> MigrationResult:
        """创建全新数据库或迁移到最新结构版本。"""
        return self._migrate.ensure_ready(progress_callback=progress_callback)

    def migrate(
        self, progress_callback: ProgressCallback | None = None
    ) -> MigrationResult:
        """执行待迁移步骤（不负责界面展示）。"""
        return self._migrate.ensure_ready(progress_callback=progress_callback)

    def get_status(self) -> MigrationStatusInfo:
        """汇总数据库结构版本与迁移历史，供设置页展示。"""
        state = self._migrate.inspect()
        history = tuple(self._convert_history(record) for record in self._migrate.history())
        return MigrationStatusInfo(
            database_file=state.database_file,
            current_version=state.current_version,
            target_version=state.target_version,
            pending_count=len(state.pending),
            is_legacy=state.is_legacy,
            is_up_to_date=state.is_up_to_date,
            history=history,
        )

    def format_progress(self, progress: MigrationProgress) -> str:
        """把迁移进度事件格式化为界面文案。"""
        return progress.message

    @staticmethod
    def _convert_history(record: MigrationRecord) -> MigrationHistoryItem:
        """把数据层迁移历史记录转换为核心层展示对象。"""
        return MigrationHistoryItem(
            from_version=record.from_version,
            to_version=record.to_version,
            description=record.description,
            applied_at=record.applied_at,
            app_version=record.app_version,
            duration_ms=record.duration_ms,
            backup_path=record.backup_path,
        )
