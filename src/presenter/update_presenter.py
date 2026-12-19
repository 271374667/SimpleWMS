"""检查更新交互协调层：驱动弹窗状态、后台检查/下载与重启更新。"""

from __future__ import annotations

from dataclasses import dataclass

import loguru
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QWidget
from qthreadwithreturn import QThreadWithReturn

from src.core.update_metadata import UpdateCheckResult, UpdateMetadata
from src.model.update_model import UpdateError, UpdateModel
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
        download_progress_signal: 下载进度信号（0-100），由后台线程发出并排队投递到界面线程。
    """

    download_progress_signal = Signal(int)

    def __init__(self, model: UpdateModel | None = None) -> None:
        super().__init__()
        self._model: UpdateModel = model or UpdateModel()
        self._dialog: UpdateDialog | None = None
        self._check_thread: QThreadWithReturn | None = None
        self._download_thread: QThreadWithReturn | None = None
        self._metadata: UpdateMetadata | None = None
        self.download_progress_signal.connect(
            self._on_download_progress,
            Qt.ConnectionType.QueuedConnection,
        )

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
        dialog.finished.connect(self._on_dialog_finished)
        dialog.setModal(True)
        self._dialog = dialog
        dialog.show_checking()
        dialog.show()
        self._start_check()
        return dialog

    def _start_check(self) -> None:
        """在后台线程检查更新。"""

        def run_check() -> _CheckOutcome:
            try:
                result = self._model.check_for_updates()
                return _CheckOutcome(result=result, error=None)
            except UpdateError as exc:
                loguru.logger.error(f"检查更新失败：{exc}")
                return _CheckOutcome(result=None, error=str(exc))
            except Exception as exc:
                loguru.logger.exception("检查更新发生未预期错误")
                return _CheckOutcome(result=None, error=f"检查更新失败：{exc}")

        thread = QThreadWithReturn(run_check)
        thread.add_done_callback(self._on_check_finished)
        thread.add_failure_callback(self._on_check_failed)
        self._check_thread = thread
        thread.start()

    def _on_check_failed(self, error: Exception) -> None:
        """处理后台检查更新的未预期异常。"""
        loguru.logger.error(f"检查更新线程异常：{error}")
        dialog = self._dialog
        if dialog is not None:
            dialog.show_error(f"检查更新失败：{error}")

    def _on_check_finished(self, outcome: _CheckOutcome) -> None:
        """处理检查更新结果。"""
        dialog = self._dialog
        if dialog is None:
            loguru.logger.info("检查更新完成时弹窗已关闭，忽略界面更新")
            return
        if outcome.error is not None:
            dialog.show_error(outcome.error)
            return
        if outcome.result is None:
            dialog.show_error("检查更新失败：未返回检查结果")
            return
        metadata = outcome.result.metadata
        if metadata is None:
            dialog.show_latest(outcome.result.current_version)
            return
        self._metadata = metadata
        dialog.show_update(metadata)
        self._start_download()

    def _start_download(self) -> None:
        """在后台线程自动下载更新包（优先增量包）。"""
        if self._metadata is None:
            return

        def on_progress(percent: int) -> None:
            self.download_progress_signal.emit(int(percent))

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

        thread = QThreadWithReturn(run_download)
        thread.add_done_callback(self._on_download_finished)
        thread.add_failure_callback(self._on_download_failed)
        self._download_thread = thread
        thread.start()

    def _on_download_failed(self, error: Exception) -> None:
        """处理后台下载更新的未预期异常。"""
        loguru.logger.error(f"下载更新线程异常：{error}")
        dialog = self._dialog
        if dialog is not None:
            dialog.show_error(f"下载更新失败：{error}")

    def _on_download_progress(self, percent: int) -> None:
        """把后台下载进度同步到弹窗。"""
        dialog = self._dialog
        if dialog is not None:
            dialog.show_download_progress(percent)

    def _on_download_finished(self, outcome: _DownloadOutcome) -> None:
        """处理下载更新结果。"""
        dialog = self._dialog
        if dialog is None:
            loguru.logger.info("更新下载完成时弹窗已关闭，忽略界面更新")
            return
        if outcome.error is not None:
            dialog.show_error(outcome.error)
            return
        if self._metadata is not None:
            dialog.show_download_ready(self._metadata)

    def _apply_update(self) -> None:
        """应用已下载的更新并重启应用。"""
        try:
            self._model.apply_pending_update_and_restart()
            loguru.logger.info("已请求 Velopack 应用更新并重启")
        except UpdateError as exc:
            loguru.logger.error(f"应用更新失败：{exc}")
            if self._dialog is not None:
                self._dialog.show_error(str(exc))
        except Exception as exc:
            loguru.logger.exception("应用更新发生未预期错误")
            if self._dialog is not None:
                self._dialog.show_error(f"应用更新失败：{exc}")

    def _on_dialog_finished(self, result: int) -> None:
        """弹窗关闭时清理引用。"""
        self._dialog = None
