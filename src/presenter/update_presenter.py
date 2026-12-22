"""检查更新交互协调层：驱动弹窗状态、后台检查/下载、离线导入与重启更新。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import loguru
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QFileDialog, QWidget
from qthreadwithreturn import QThreadWithReturn

from src.common.backup_manager import BackupManager
from src.core.update_metadata import UpdateCheckResult, UpdateMetadata
from src.model.update_model import UpdateError, UpdateModel
from src.utils.background_task_control import BackgroundTaskControl
from src.view.update_dialog import UpdateDialog


@dataclass(frozen=True)
class _CheckOutcome:
    """后台检查更新线程的返回结果。"""

    result: UpdateCheckResult | None
    error: str | None


@dataclass(frozen=True)
class _DownloadOutcome:
    """后台下载更新线程的返回结果。"""

    error: str | None


class UpdatePresenter(QObject):
    """协调检查更新弹窗与后台更新任务。

    Attributes:
        download_progress_signal: 下载进度信号（任务序号, 0-100 百分比），
            由后台线程发出并排队投递到界面线程。
    """

    download_progress_signal = Signal(int, int)

    def __init__(
        self,
        model: UpdateModel | None = None,
        backup_manager: BackupManager | None = None,
    ) -> None:
        super().__init__()
        self._model: UpdateModel = model or UpdateModel()
        self._backup_manager: BackupManager = backup_manager or BackupManager()
        self._dialog: UpdateDialog | None = None
        self._check_thread: QThreadWithReturn | None = None
        self._download_thread: QThreadWithReturn | None = None
        self._offline_thread: QThreadWithReturn | None = None
        self._metadata: UpdateMetadata | None = None
        self._operation_id: int = 0
        self._is_offline: bool = False
        self.download_progress_signal.connect(
            self._on_download_progress,
            Qt.ConnectionType.QueuedConnection,
        )

    def has_running_background_tasks(self) -> bool:
        """判断检查更新、离线包导入或下载是否有后台任务在运行。"""
        return any(
            BackgroundTaskControl.is_running(thread)
            for thread in (
                self._check_thread,
                self._offline_thread,
                self._download_thread,
            )
        )

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止更新相关后台任务。"""
        self._operation_id += 1
        for thread in (
            self._check_thread,
            self._offline_thread,
            self._download_thread,
        ):
            BackgroundTaskControl.stop(thread)

    def open(self, parent: QWidget | None = None) -> UpdateDialog:
        """打开检查更新弹窗并立即开始后台检查。

        Args:
            parent: 弹窗父控件。

        Returns:
            当前展示的弹窗实例。
        """
        if self._dialog is not None:
            self._dialog.raise_()
            self._dialog.activateWindow()
            return self._dialog

        dialog = UpdateDialog(parent)
        dialog.apply_requested.connect(self._apply_update)
        dialog.import_offline_requested.connect(self._choose_offline_package)
        dialog.finished.connect(self._on_dialog_finished)
        dialog.setModal(True)
        self._dialog = dialog
        dialog.show_checking()
        dialog.show()
        self._start_check()
        return dialog

    def _start_check(self) -> None:
        """在后台线程并行检查所有更新源。"""
        self._operation_id += 1
        generation = self._operation_id
        self._is_offline = False
        self._metadata = None

        def run_check() -> _CheckOutcome:
            try:
                result = self._model.check_for_updates()
                return _CheckOutcome(result=result, error=None)
            except UpdateError as exc:
                loguru.logger.warning(str(exc))
                return _CheckOutcome(result=None, error=str(exc))
            except Exception as exc:
                # 顶层兜底：按超时、HTTP 状态码、TLS 等具体原因展示
                loguru.logger.error(f"检查更新发生未预期错误：{exc}")
                reason = UpdateModel.describe_exception(exc)
                return _CheckOutcome(
                    result=None,
                    error=f"检查更新失败：{reason}",
                )

        def on_done(outcome: _CheckOutcome) -> None:
            self._on_check_finished(generation, outcome)

        def on_failure(error: Exception) -> None:
            self._on_check_failed(generation, error)

        thread = QThreadWithReturn(run_check)
        thread.add_done_callback(on_done)
        thread.add_failure_callback(on_failure)
        self._check_thread = thread
        thread.start()

    def _on_check_failed(self, generation: int, error: Exception) -> None:
        """处理后台检查更新的未预期异常。"""
        if generation != self._operation_id:
            loguru.logger.info("忽略已过期的检查更新异常")
            return
        loguru.logger.error(f"检查更新线程异常：{error}")
        reason = UpdateModel.describe_exception(error)
        self._show_error(f"检查更新失败：{reason}")

    def _on_check_finished(self, generation: int, outcome: _CheckOutcome) -> None:
        """处理检查更新结果。"""
        if generation != self._operation_id:
            loguru.logger.info("忽略已过期的检查更新结果")
            return
        dialog = self._dialog
        if dialog is None:
            loguru.logger.info("检查更新完成时弹窗已关闭，忽略界面更新")
            return
        if outcome.error is not None:
            self._show_error(outcome.error)
            return
        if outcome.result is None:
            self._show_error("检查更新失败：未返回检查结果")
            return
        metadata = outcome.result.metadata
        if metadata is None:
            dialog.show_latest(outcome.result.current_version)
            return
        self._metadata = metadata
        dialog.show_update(metadata)
        self._start_download()

    def _choose_offline_package(self) -> None:
        """选择离线更新包文件并开始后台导入。"""
        dialog = self._dialog
        if dialog is None:
            return
        file_path, _selected_filter = QFileDialog.getOpenFileName(
            dialog,
            "导入离线更新包",
            "",
            "离线更新包 (*.zip *.nupkg);;所有文件 (*)",
        )
        if not file_path:
            return
        self._start_offline_import(Path(file_path))

    def _start_offline_import(self, package_path: Path) -> None:
        """在后台线程解析并导入离线更新包。"""
        self._operation_id += 1
        generation = self._operation_id
        self._is_offline = True
        self._metadata = None
        dialog = self._dialog
        if dialog is not None:
            dialog.show_importing_offline(package_path.name)

        def run_import() -> _CheckOutcome:
            try:
                result = self._model.prepare_offline_update(package_path)
                return _CheckOutcome(result=result, error=None)
            except UpdateError as exc:
                loguru.logger.error(f"导入离线更新包失败：{exc}")
                return _CheckOutcome(result=None, error=str(exc))
            except Exception as exc:
                loguru.logger.exception("导入离线更新包发生未预期错误")
                return _CheckOutcome(
                    result=None,
                    error=f"导入离线更新包失败：{exc}",
                )

        def on_done(outcome: _CheckOutcome) -> None:
            self._on_offline_prepare_finished(generation, outcome)

        def on_failure(error: Exception) -> None:
            self._on_offline_prepare_failed(generation, error)

        thread = QThreadWithReturn(run_import)
        thread.add_done_callback(on_done)
        thread.add_failure_callback(on_failure)
        self._offline_thread = thread
        thread.start()

    def _on_offline_prepare_failed(self, generation: int, error: Exception) -> None:
        """处理离线更新包解析线程的未预期异常。"""
        if generation != self._operation_id:
            loguru.logger.info("忽略已过期的离线更新包异常")
            return
        loguru.logger.error(f"离线更新包解析线程异常：{error}")
        self._show_offline_error(f"导入离线更新包失败：{error}")

    def _on_offline_prepare_finished(
        self, generation: int, outcome: _CheckOutcome
    ) -> None:
        """处理离线更新包导入结果。"""
        if generation != self._operation_id:
            loguru.logger.info("忽略已过期的离线更新包解析结果")
            return
        dialog = self._dialog
        if dialog is None:
            loguru.logger.info("离线更新包解析完成时弹窗已关闭，忽略界面更新")
            return
        if outcome.error is not None:
            dialog.show_offline_error(outcome.error)
            return
        if outcome.result is None:
            dialog.show_offline_error("导入离线更新包失败：未返回检查结果")
            return
        metadata = outcome.result.metadata
        if metadata is None:
            dialog.show_offline_error("离线更新包中没有可用的更新。")
            return
        self._metadata = metadata
        dialog.show_offline_update(metadata)
        self._start_download()

    def _start_download(self) -> None:
        """在后台线程自动下载更新包（优先增量包）。"""
        if self._metadata is None:
            return
        generation = self._operation_id

        def on_progress(percent: int) -> None:
            self.download_progress_signal.emit(generation, int(percent))

        def run_download() -> _DownloadOutcome:
            try:
                self._model.download_pending_update(on_progress)
                return _DownloadOutcome(error=None)
            except UpdateError as exc:
                loguru.logger.error(f"下载更新失败：{exc}")
                return _DownloadOutcome(error=str(exc))
            except Exception as exc:
                loguru.logger.exception("下载更新发生未预期错误")
                return _DownloadOutcome(error=f"下载更新失败：{exc}")

        def on_done(outcome: _DownloadOutcome) -> None:
            self._on_download_finished(generation, outcome)

        def on_failure(error: Exception) -> None:
            self._on_download_failed(generation, error)

        thread = QThreadWithReturn(run_download)
        thread.add_done_callback(on_done)
        thread.add_failure_callback(on_failure)
        self._download_thread = thread
        thread.start()

    def _on_download_failed(self, generation: int, error: Exception) -> None:
        """处理后台下载更新的未预期异常。"""
        if generation != self._operation_id:
            loguru.logger.info("忽略已过期的下载更新异常")
            return
        loguru.logger.error(f"下载更新线程异常：{error}")
        self._show_error(f"下载更新失败：{error}")

    def _on_download_progress(self, generation: int, percent: int) -> None:
        """把后台下载进度同步到弹窗。"""
        if generation != self._operation_id:
            return
        dialog = self._dialog
        if dialog is not None:
            dialog.show_download_progress(percent)

    def _on_download_finished(self, generation: int, outcome: _DownloadOutcome) -> None:
        """处理下载更新结果。"""
        if generation != self._operation_id:
            loguru.logger.info("忽略已过期的下载更新结果")
            return
        dialog = self._dialog
        if dialog is None:
            loguru.logger.info("更新下载完成时弹窗已关闭，忽略界面更新")
            return
        if outcome.error is not None:
            self._show_error(outcome.error)
            return
        if self._metadata is not None:
            dialog.show_download_ready(self._metadata)

    def _apply_update(self) -> None:
        """备份当前数据库后应用已下载的更新并重启应用。"""
        dialog = self._dialog
        if dialog is not None:
            dialog.show_backup_status("正在备份当前数据库...")
        try:
            backup_info = self._backup_manager.create_backup("before_update")
            loguru.logger.info(f"应用更新前已备份数据库：{backup_info.path}")
        except Exception as exc:
            loguru.logger.error(f"应用更新前备份失败：{exc}")
            message = f"应用更新前备份失败，已取消更新：{exc}"
            if dialog is not None:
                dialog.show_apply_error(message)
            else:
                self._show_error(message)
            return

        if dialog is not None:
            dialog.show_applying()
        try:
            self._model.apply_pending_update_and_restart()
            loguru.logger.info("已请求 Velopack 应用更新并重启")
        except UpdateError as exc:
            loguru.logger.error(f"应用更新失败：{exc}")
            if dialog is not None:
                dialog.show_apply_error(str(exc))
            else:
                self._show_error(str(exc))
        except Exception as exc:
            loguru.logger.exception("应用更新发生未预期错误")
            message = f"应用更新失败：{exc}"
            if dialog is not None:
                dialog.show_apply_error(message)
            else:
                self._show_error(message)

    def _show_error(self, message: str) -> None:
        """按当前流程来源在弹窗中显示错误。"""
        dialog = self._dialog
        if dialog is None:
            return
        if self._is_offline:
            dialog.show_offline_error(message)
        else:
            dialog.show_error(message)

    def _show_offline_error(self, message: str) -> None:
        """在弹窗中显示离线更新错误。"""
        dialog = self._dialog
        if dialog is not None:
            dialog.show_offline_error(message)

    def _on_dialog_finished(self, result: int) -> None:
        """弹窗关闭时清理引用并让过期后台任务失效。"""
        self._operation_id += 1
        self._dialog = None
        self._is_offline = False
