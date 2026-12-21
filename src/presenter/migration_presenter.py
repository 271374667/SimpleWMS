"""启动时数据库结构升级协调层。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import loguru
from PySide6.QtCore import QObject, Qt, Signal
from qthreadwithreturn import QThreadWithReturn

from src.common.database.migrate import (
    MigrationError,
    MigrationProgress,
    MigrationResult,
    SchemaState,
)
from src.model.migration_model import MigrationModel
from src.utils.export_folder_opener import ExportFolderOpener
from src.view.migration_dialog import MigrationDialog


@dataclass(frozen=True)
class StartupMigrationOutcome:
    """启动迁移流程结果。

    Attributes:
        succeeded: 是否可以继续进入软件主流程。
        result: 实际执行的迁移/初始化结果；无需迁移时为 None。
        notice: 需要在主窗口展示的升级成功提示；无需提示时为 None。
        error_message: 失败原因；成功时为 None。
    """

    succeeded: bool
    result: MigrationResult | None = None
    notice: str | None = None
    error_message: str | None = None


class MigrationPresenter(QObject):
    """在软件启动阶段检查数据库结构并在需要时执行自动升级。

    Attributes:
        progress_updated: 后台迁移线程发来的进度事件信号（排队投递到界面线程）。
    """

    progress_updated = Signal(object)

    def __init__(self, model: MigrationModel | None = None) -> None:
        super().__init__()
        self._model = model or MigrationModel()
        self._thread: QThreadWithReturn | None = None
        self._dialog: MigrationDialog | None = None
        self._backup_path: Path | None = None
        self._result: MigrationResult | None = None
        self._error: Exception | None = None
        self.progress_updated.connect(
            self._on_progress, Qt.ConnectionType.QueuedConnection
        )

    def get_model(self) -> MigrationModel:
        """返回迁移业务模型。"""
        return self._model

    def run_startup_if_needed(self) -> StartupMigrationOutcome:
        """检查数据库结构并在需要时显示升级弹窗；本身是阻塞调用。

        Returns:
            启动迁移结果；``succeeded`` 为 False 时调用方应退出启动流程。
        """
        try:
            state = self._model.inspect()
        except MigrationError as error:
            loguru.logger.error(f"数据库结构检查失败：{error}")
            self._show_fatal_dialog("数据库结构检查失败", str(error))
            return StartupMigrationOutcome(
                succeeded=False, error_message=str(error)
            )
        except Exception as error:
            loguru.logger.exception("数据库结构检查发生未预期错误")
            self._show_fatal_dialog("数据库结构检查失败", f"检查数据库时出错：{error}")
            return StartupMigrationOutcome(
                succeeded=False, error_message=str(error)
            )

        if state.is_up_to_date:
            return StartupMigrationOutcome(succeeded=True)

        if state.needs_initialization:
            try:
                result = self._model.ensure_ready()
            except MigrationError as error:
                loguru.logger.error(f"创建数据库结构失败：{error}")
                self._show_fatal_dialog("数据库初始化失败", str(error))
                return StartupMigrationOutcome(
                    succeeded=False, error_message=str(error)
                )
            return StartupMigrationOutcome(succeeded=True, result=result)

        return self._run_migration_dialog(state)

    def _run_migration_dialog(self, state: SchemaState) -> StartupMigrationOutcome:
        """显示升级弹窗并在后台线程执行迁移。"""
        self._backup_path = None
        self._result = None
        self._error = None
        dialog = MigrationDialog()
        self._dialog = dialog
        dialog.set_version_transition(state.current_version, state.target_version)
        dialog.open_backup_folder_requested.connect(self._open_backup_folder)
        dialog.exit_requested.connect(dialog.reject)

        def run_migration() -> MigrationResult:
            return self._model.migrate(progress_callback=self._emit_progress)

        def finished(result: MigrationResult) -> None:
            self._result = result
            dialog.set_busy(False)
            dialog.accept()

        def failed(error: Exception) -> None:
            self._error = error
            loguru.logger.error(f"数据库结构升级失败：{error}")
            if isinstance(error, MigrationError):
                message = str(error)
            else:
                message = f"数据库结构升级失败：{error}"
            dialog.show_failure(message, self._backup_path)

        thread = QThreadWithReturn(run_migration)
        thread.add_done_callback(finished)
        thread.add_failure_callback(failed)
        self._thread = thread
        thread.start()
        dialog.exec()
        self._dialog = None

        if self._error is not None:
            return StartupMigrationOutcome(
                succeeded=False, error_message=str(self._error)
            )
        if self._result is None:
            return StartupMigrationOutcome(
                succeeded=False, error_message="升级窗口在迁移完成前被关闭"
            )
        notice: str | None = None
        if self._result.status == "migrated":
            notice = (
                f"数据库结构已升级：v{self._result.previous_version} → "
                f"v{self._result.current_version}"
            )
            if self._result.backup_path is not None:
                notice += f"，升级前备份：{self._result.backup_path.name}"
        return StartupMigrationOutcome(
            succeeded=True, result=self._result, notice=notice
        )

    def _emit_progress(self, progress: MigrationProgress) -> None:
        """在后台线程中转发迁移进度事件到界面线程。"""
        self.progress_updated.emit(progress)

    def _on_progress(self, progress: MigrationProgress) -> None:
        """在界面线程中记录备份路径并转发给弹窗。"""
        if progress.backup_path is not None:
            self._backup_path = progress.backup_path
        dialog = self._dialog
        if dialog is not None:
            dialog.set_progress(progress)

    def _open_backup_folder(self) -> None:
        """打开升级前备份所在目录并选中备份文件。"""
        backup_path = self._backup_path
        if backup_path is None:
            return
        if backup_path.exists():
            ExportFolderOpener.open_and_select(backup_path)
            return
        parent = backup_path.parent
        if parent.exists():
            os.startfile(parent)

    def _show_fatal_dialog(self, title: str, message: str) -> None:
        """显示无法开始迁移的致命错误弹窗。"""
        dialog = MigrationDialog()
        dialog.set_busy(False)
        dialog.show_fatal(title, message)
        dialog.exit_requested.connect(dialog.reject)
        dialog.exec()
