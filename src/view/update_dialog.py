"""检查更新弹窗视图。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QApplication, QGridLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    MessageBoxBase,
    ProgressBar,
    StrongBodyLabel,
    SubtitleLabel,
    TextBrowser,
)

from src.core.update_metadata import UpdateMetadata


class UpdateDialog(MessageBoxBase):
    """展示更新元数据、下载进度与重启入口的弹窗。

    Attributes:
        apply_requested: 用户确认立即重启应用更新时发出的信号。
    """

    apply_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_ready: bool = False

        self.title_label = SubtitleLabel("检查更新", self.widget)
        self.status_label = BodyLabel("正在检查更新，请稍候……", self.widget)
        self.status_label.setWordWrap(True)

        self.info_widget = QWidget(self.widget)
        self.info_layout = QGridLayout(self.info_widget)
        self.info_layout.setContentsMargins(0, 0, 0, 0)
        self.info_layout.setHorizontalSpacing(24)
        self.info_layout.setVerticalSpacing(8)

        self.current_version_label = BodyLabel("-", self.info_widget)
        self.latest_version_label = BodyLabel("-", self.info_widget)
        self.release_date_label = BodyLabel("-", self.info_widget)
        self.update_type_label = BodyLabel("-", self.info_widget)
        self.download_size_label = BodyLabel("-", self.info_widget)
        self.full_size_label = BodyLabel("-", self.info_widget)
        self.base_version_label = BodyLabel("-", self.info_widget)
        self.package_id_label = BodyLabel("-", self.info_widget)
        self.file_names_label = BodyLabel("-", self.info_widget)
        self.file_names_label.setWordWrap(True)
        self.source_label = BodyLabel("-", self.info_widget)
        self.source_label.setWordWrap(True)
        self.checksum_label = BodyLabel("-", self.info_widget)

        rows: tuple[tuple[str, BodyLabel], ...] = (
            ("当前版本", self.current_version_label),
            ("最新版本", self.latest_version_label),
            ("发布日期", self.release_date_label),
            ("更新方式", self.update_type_label),
            ("本次下载大小", self.download_size_label),
            ("完整包大小", self.full_size_label),
            ("基础版本", self.base_version_label),
            ("更新包 ID", self.package_id_label),
            ("更新包文件名", self.file_names_label),
            ("更新源", self.source_label),
            ("SHA256", self.checksum_label),
        )
        for row_index, (caption, value_label) in enumerate(rows):
            caption_label = CaptionLabel(caption, self.info_widget)
            caption_label.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop
            )
            self.info_layout.addWidget(caption_label, row_index, 0)
            self.info_layout.addWidget(value_label, row_index, 1)
        self.info_layout.setColumnStretch(1, 1)

        self.notes_title_label = StrongBodyLabel("更新说明", self.widget)
        self.notes_browser = TextBrowser(self.widget)
        self.notes_browser.setOpenExternalLinks(True)
        self.notes_browser.setMinimumHeight(180)
        self.notes_browser.setPlainText("正在获取更新信息……")

        self.progress_bar = ProgressBar(self.widget)
        self.progress_bar.setVal(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.hide()

        self.viewLayout.addWidget(self.title_label)
        self.viewLayout.addWidget(self.status_label)
        self.viewLayout.addWidget(self.info_widget)
        self.viewLayout.addWidget(self.notes_title_label)
        self.viewLayout.addWidget(self.notes_browser)
        self.viewLayout.addWidget(self.progress_bar)

        self.yesButton.setText("立即重启更新")
        self.yesButton.setEnabled(False)
        self.cancelButton.setText("关闭")
        self.widget.setMinimumWidth(560)

    def show_checking(self) -> None:
        """切换到正在检查更新的初始状态。"""
        self._is_ready = False
        self.title_label.setText("检查更新")
        self.status_label.setText("正在检查更新，请稍候……")
        self._reset_metadata()
        self.notes_browser.setPlainText("正在获取更新信息……")
        self.progress_bar.hide()
        self.progress_bar.setVal(0)
        self.yesButton.setEnabled(False)

    def show_latest(self, current_version: str) -> None:
        """显示当前已是最新版本的状态。

        Args:
            current_version: 当前安装的版本号。
        """
        self._is_ready = False
        self.title_label.setText("检查更新")
        self.status_label.setText(f"当前已是最新版本（v{current_version}）。")
        self.current_version_label.setText(f"v{current_version}")
        self.latest_version_label.setText(f"v{current_version}")
        self.notes_browser.setPlainText("当前没有可用的更新。")
        self.progress_bar.hide()
        self.yesButton.setEnabled(False)

    def show_error(self, message: str) -> None:
        """显示检查或下载更新失败的信息。

        Args:
            message: 面向用户的错误描述。
        """
        self._is_ready = False
        self.title_label.setText("检查更新")
        self.status_label.setText(message)
        self.notes_browser.setPlainText("更新流程未能完成，请稍后重试。")
        self.progress_bar.hide()
        self.yesButton.setEnabled(False)

    def show_update(self, metadata: UpdateMetadata) -> None:
        """展示发现的更新元数据，并进入下载状态。

        Args:
            metadata: 本次可用更新的展示元数据。
        """
        self._is_ready = False
        self.title_label.setText("发现新版本")
        self.status_label.setText(
            f"发现新版本 v{metadata.latest_version}，正在自动下载"
            f"{'增量更新' if metadata.is_delta else '完整更新'}……"
        )

        self.current_version_label.setText(f"v{metadata.current_version}")
        self.latest_version_label.setText(f"v{metadata.latest_version}")
        self.release_date_label.setText(metadata.release_date)
        self.update_type_label.setText(
            "增量更新" if metadata.is_delta else "完整更新"
        )
        self.download_size_label.setText(
            UpdateMetadata.format_size(metadata.download_size)
        )
        self.full_size_label.setText(UpdateMetadata.format_size(metadata.full_size))
        self.base_version_label.setText(
            f"v{metadata.base_version}" if metadata.base_version else "-"
        )
        self.package_id_label.setText(metadata.package_id)
        self.file_names_label.setText("\n".join(metadata.file_names) or "-")
        self.source_label.setText(metadata.source)
        short_checksum = (
            f"{metadata.sha256[:16]}…{metadata.sha256[-8:]}"
            if metadata.sha256
            else "-"
        )
        self.checksum_label.setText(short_checksum)
        self.checksum_label.setToolTip(metadata.sha256 or "无校验值")

        if metadata.notes_markdown:
            self.notes_browser.setMarkdown(metadata.notes_markdown)
        else:
            self.notes_browser.setPlainText("暂无更新说明")

        self.progress_bar.show()
        self.progress_bar.setVal(0)
        self.yesButton.setEnabled(False)

    def show_download_progress(self, percent: int) -> None:
        """更新下载进度。

        Args:
            percent: 进度百分比（0-100）。
        """
        self.progress_bar.show()
        self.progress_bar.setVal(max(0, min(100, percent)))

    def show_download_ready(self, metadata: UpdateMetadata) -> None:
        """显示更新已下载完成并允许立即重启更新。

        Args:
            metadata: 本次可用更新的展示元数据。
        """
        self._is_ready = True
        self.status_label.setText(
            f"v{metadata.latest_version} 已下载完成，点击“立即重启更新”完成安装"
            "（或下次启动时自动应用）。"
        )
        self.progress_bar.show()
        self.progress_bar.setVal(100)
        self.yesButton.setEnabled(True)

    def show_applying(self) -> None:
        """显示正在重启应用更新的状态。"""
        self._is_ready = False
        self.status_label.setText("正在重启应用并安装更新……")
        self.yesButton.setEnabled(False)

    def validate(self) -> bool:
        """拦截默认的确认关闭行为，改为发出应用更新请求。"""
        if not self._is_ready:
            return False
        self.show_applying()
        self.apply_requested.emit()
        return False

    def _reset_metadata(self) -> None:
        """把元数据标签恢复为占位符。"""
        for label in (
            self.current_version_label,
            self.latest_version_label,
            self.release_date_label,
            self.update_type_label,
            self.download_size_label,
            self.full_size_label,
            self.base_version_label,
            self.package_id_label,
            self.file_names_label,
            self.source_label,
            self.checksum_label,
        ):
            label.setText("-")
        self.checksum_label.setToolTip("")


if __name__ == "__main__":
    app = QApplication([])
    dialog = UpdateDialog()
    dialog.show_checking()
    dialog.show()
    app.exec()
