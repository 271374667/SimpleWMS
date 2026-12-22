"""UpdateDialog 测试：元数据展示、状态切换与确认重启信号。"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from src.core.update_metadata import UpdateMetadata
from src.view.update_dialog import UpdateDialog


def _metadata(is_delta: bool = True) -> UpdateMetadata:
    return UpdateMetadata(
        current_version="1.10.13",
        latest_version="0.1.0",
        release_date="2026-12-19",
        notes_markdown="## 更新内容\n\n- 新增自动更新",
        is_delta=is_delta,
        download_size=12_345 if is_delta else 500_000,
        delta_size=12_345 if is_delta else None,
        full_size=500_000,
        base_version="1.10.13" if is_delta else None,
        package_id="Bemake.SimpleWMS",
        file_names=(
            (
                "Bemake.SimpleWMS-0.1.0-delta.nupkg"
                if is_delta
                else "Bemake.SimpleWMS-0.1.0-full.nupkg"
            ),
        ),
        sha256="ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890",
        source="GitHub：https://github.com/271374667/SimpleWMS",
    )


class TestUpdateDialog:
    def test_checking_latest_and_error_states(self, qapp):
        parent = QWidget()
        parent.resize(1100, 800)
        dialog = UpdateDialog(parent)
        dialog.show_checking()
        assert "正在检查更新" in dialog.status_label.text()
        assert dialog.yesButton.isEnabled() is False
        assert dialog.progress_bar.isHidden()

        dialog.show_latest("1.10.13")
        assert "最新版本" in dialog.status_label.text()
        assert "1.10.13" in dialog.status_label.text()
        assert dialog.current_version_label.text() == "v1.10.13"
        assert dialog.yesButton.isEnabled() is False

        dialog.show_error("检查更新失败：网络不可用")
        assert dialog.status_label.text() == "检查更新失败：网络不可用"
        assert dialog.yesButton.isEnabled() is False
        dialog.close()
        parent.close()

    def test_metadata_display_and_ready_state_emits_apply_signal(self, qapp):
        parent = QWidget()
        parent.resize(1100, 800)
        dialog = UpdateDialog(parent)
        metadata = _metadata(is_delta=True)
        applied: list[bool] = []
        dialog.apply_requested.connect(lambda: applied.append(True))

        dialog.show_update(metadata)
        assert dialog.title_label.text() == "发现新版本"
        assert dialog.latest_version_label.text() == "v0.1.0"
        assert dialog.release_date_label.text() == "2026-12-19"
        assert dialog.update_type_label.text() == "增量更新"
        assert dialog.download_size_label.text() == "12.1 KB"
        assert metadata.source in dialog.source_label.text()
        assert "新增自动更新" in dialog.notes_browser.toPlainText()
        assert dialog.progress_bar.isHidden() is False
        # 弹窗内容面板高度受窗口约束，包含按钮区，不会溢出覆盖按钮
        assert dialog.widget.height() <= dialog.height()
        assert (
            dialog.widget.height()
            >= dialog.viewLayout.contentsMargins().top()
            + dialog.notes_browser.minimumHeight()
            + dialog.buttonGroup.height()
        )
        assert dialog.yesButton.isEnabled() is False

        # 未就绪时 validate 不触发应用请求
        assert dialog.validate() is False
        assert applied == []

        dialog.show_download_progress(45)
        assert dialog.progress_bar.val == 45

        dialog.show_download_ready(metadata)
        assert dialog.yesButton.isEnabled() is True
        assert "已下载完成" in dialog.status_label.text()

        # 就绪后点击确认按钮发出 apply_requested 且不关闭弹窗
        dialog.yesButton.click()
        assert applied == [True]
        assert dialog.yesButton.isEnabled() is False
        dialog.close()
        parent.close()

    def test_full_update_metadata_display(self, qapp):
        parent = QWidget()
        parent.resize(1100, 800)
        dialog = UpdateDialog(parent)
        dialog.show_update(_metadata(is_delta=False))
        assert dialog.update_type_label.text() == "完整更新"
        assert dialog.download_size_label.text() == "488.3 KB"
        dialog.close()
        parent.close()

    def test_offline_import_button_and_states(self, qapp):
        parent = QWidget()
        parent.resize(1100, 800)
        dialog = UpdateDialog(parent)
        emitted: list[bool] = []
        dialog.import_offline_requested.connect(lambda: emitted.append(True))

        dialog.show_checking()
        assert dialog.offline_import_button.text() == "导入离线更新包"
        assert dialog.offline_import_button.isEnabled() is True
        dialog.offline_import_button.click()
        assert emitted == [True]

        dialog.show_importing_offline("SimpleWMS-v1.0.1-offline-delta.zip")
        assert dialog.title_label.text() == "离线更新"
        assert "正在读取离线更新包" in dialog.status_label.text()
        assert "SimpleWMS-v1.0.1-offline-delta.zip" in dialog.status_label.text()
        assert dialog.offline_import_button.isEnabled() is False
        assert dialog.yesButton.isEnabled() is False

        metadata = _metadata(is_delta=True)
        dialog.show_offline_update(metadata)
        assert dialog.title_label.text() == "离线更新"
        assert "已导入离线更新包" in dialog.status_label.text()
        assert dialog.latest_version_label.text() == "v0.1.0"
        assert dialog.progress_bar.isHidden() is False
        assert dialog.offline_import_button.isEnabled() is True
        assert dialog.yesButton.isEnabled() is False

        dialog.show_download_ready(metadata)
        assert dialog.yesButton.isEnabled() is True

        dialog.show_offline_error("导入离线更新包失败：格式错误")
        assert dialog.title_label.text() == "离线更新"
        assert dialog.status_label.text() == "导入离线更新包失败：格式错误"
        assert dialog.offline_import_button.isEnabled() is True
        assert dialog.yesButton.isEnabled() is False

        dialog.show_applying()
        assert dialog.offline_import_button.isEnabled() is False
        dialog.close()
        parent.close()
