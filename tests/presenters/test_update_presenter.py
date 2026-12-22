"""UpdatePresenter 测试：检查、自动下载、状态流转与重启回调。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QWidget
import pytest

import src.presenter.update_presenter as update_presenter_module
from src.core.update_metadata import UpdateCheckResult, UpdateMetadata
from src.model.update_model import UpdateError
from src.presenter.update_presenter import UpdatePresenter


def _metadata() -> UpdateMetadata:
    return UpdateMetadata(
        current_version="1.10.12",
        latest_version="0.1.0",
        release_date="2026-12-19",
        notes_markdown="## 更新内容\n\n- 新增自动更新",
        is_delta=True,
        download_size=12_345,
        delta_size=12_345,
        full_size=500_000,
        base_version="1.10.12",
        package_id="Bemake.SimpleWMS",
        file_names=("Bemake.SimpleWMS-0.1.0-delta.nupkg",),
        sha256="SHA256",
        source="本地更新源：releases",
    )


class SyncQThreadWithReturn:
    """同步执行的 QThreadWithReturn 替身，支持完成与失败回调。"""

    def __init__(self, func, *args, **kwargs) -> None:
        self._func = func
        self._args = args
        self._kwargs = kwargs
        self._done_callbacks: list = []
        self._failure_callbacks: list = []

    def add_done_callback(self, callback) -> None:
        self._done_callbacks.append(callback)

    def add_failure_callback(self, callback) -> None:
        self._failure_callbacks.append(callback)

    def start(self) -> None:
        try:
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:
            for callback in self._failure_callbacks:
                callback(exc)
            return
        for callback in self._done_callbacks:
            callback(result)


class FakeModel:
    def __init__(
        self,
        *,
        result: UpdateCheckResult | None = None,
        check_error: Exception | None = None,
        download_error: Exception | None = None,
        apply_error: Exception | None = None,
        offline_result: UpdateCheckResult | None = None,
        offline_error: Exception | None = None,
    ) -> None:
        self.result = result
        self.check_error = check_error
        self.download_error = download_error
        self.apply_error = apply_error
        self.offline_result = offline_result
        self.offline_error = offline_error
        self.check_calls = 0
        self.download_calls = 0
        self.apply_calls = 0
        self.offline_paths: list[Path] = []

    def check_for_updates(self) -> UpdateCheckResult:
        self.check_calls += 1
        if self.check_error is not None:
            raise self.check_error
        assert self.result is not None
        return self.result

    def prepare_offline_update(self, package_path: Path) -> UpdateCheckResult:
        self.offline_paths.append(Path(package_path))
        if self.offline_error is not None:
            raise self.offline_error
        assert self.offline_result is not None
        return self.offline_result

    def download_pending_update(self, progress_callback=None) -> None:
        self.download_calls += 1
        if self.download_error is not None:
            raise self.download_error
        if progress_callback is not None:
            progress_callback(25)
            progress_callback(100)

    def apply_pending_update_and_restart(self) -> None:
        self.apply_calls += 1
        if self.apply_error is not None:
            raise self.apply_error


@pytest.fixture(autouse=True)
def sync_threads(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        update_presenter_module, "QThreadWithReturn", SyncQThreadWithReturn
    )


class TestUpdatePresenter:
    def test_update_found_auto_downloads_then_applies_on_click(self, qapp):
        metadata = _metadata()
        model = FakeModel(result=UpdateCheckResult("1.10.12", metadata))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()

        assert model.check_calls == 1
        assert model.download_calls == 1
        assert dialog.latest_version_label.text() == "v0.1.0"
        assert dialog.progress_bar.val == 100
        assert dialog.yesButton.isEnabled() is True

        dialog.yesButton.click()
        assert model.apply_calls == 1
        assert "正在重启" in dialog.status_label.text()
        dialog.close()
        parent.close()

    def test_no_update_shows_latest_state(self, qapp):
        model = FakeModel(result=UpdateCheckResult("1.10.12", None))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        assert model.download_calls == 0
        assert "当前已是最新版本" in dialog.status_label.text()
        assert dialog.yesButton.isEnabled() is False
        dialog.close()
        parent.close()

    def test_check_error_is_displayed(self, qapp):
        model = FakeModel(check_error=UpdateError("当前程序不是通过 Velopack 安装的"))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        assert "Velopack" in dialog.status_label.text()
        assert model.download_calls == 0
        dialog.close()
        parent.close()

    def test_unexpected_check_exception_shows_distinct_http_error(self, qapp):
        model = FakeModel(check_error=RuntimeError("HTTP Error 404: Not Found"))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        assert "HTTP 404" in dialog.status_label.text()
        assert "资源不存在" in dialog.status_label.text()
        assert "连接超时" not in dialog.status_label.text()
        assert model.download_calls == 0
        dialog.close()
        parent.close()

    def test_download_error_is_displayed(self, qapp):
        model = FakeModel(
            result=UpdateCheckResult("1.10.12", _metadata()),
            download_error=UpdateError("下载更新失败：网络中断"),
        )
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        assert "下载更新失败" in dialog.status_label.text()
        assert dialog.yesButton.isEnabled() is False
        dialog.close()
        parent.close()

    def test_apply_error_is_displayed(self, qapp):
        model = FakeModel(
            result=UpdateCheckResult("1.10.12", _metadata()),
            apply_error=UpdateError("应用更新失败：文件占用"),
        )
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        dialog.yesButton.click()
        assert model.apply_calls == 1
        assert "应用更新失败" in dialog.status_label.text()
        dialog.close()
        parent.close()

    def test_reopen_while_dialog_exists_does_not_recheck(self, qapp):
        model = FakeModel(result=UpdateCheckResult("1.10.12", None))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        first = presenter.open(parent)
        qapp.processEvents()
        second = presenter.open(parent)
        assert first is second
        assert model.check_calls == 1
        first.close()
        parent.close()

    def _patch_file_dialog(
        self, monkeypatch: pytest.MonkeyPatch, selected_path: str
    ) -> None:
        class FakeFileDialog:
            @staticmethod
            def getOpenFileName(*args, **kwargs) -> tuple[str, str]:
                return selected_path, "离线更新包 (*.zip *.nupkg)"

        monkeypatch.setattr(
            update_presenter_module, "QFileDialog", FakeFileDialog
        )

    def test_offline_import_after_check_error_then_applies(
        self, qapp, monkeypatch: pytest.MonkeyPatch, tmp_path
    ):
        offline_metadata = UpdateMetadata(
            current_version="1.10.12",
            latest_version="1.1.0",
            release_date="2026-12-21",
            notes_markdown="## 更新内容\n\n- 离线更新",
            is_delta=True,
            download_size=12_345,
            delta_size=12_345,
            full_size=500_000,
            base_version="1.10.12",
            package_id="PythonImporter.SimpleWMS",
            file_names=("PythonImporter.SimpleWMS-1.1.0-delta.nupkg",),
            sha256="SHA256",
            source="离线更新包：offline.zip",
        )
        model = FakeModel(
            check_error=UpdateError("检查更新失败：无法连接 GitHub / Gitee"),
            offline_result=UpdateCheckResult("1.10.12", offline_metadata),
        )
        package = tmp_path / "offline.zip"
        self._patch_file_dialog(monkeypatch, str(package))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        assert "检查更新失败" in dialog.status_label.text()

        dialog.offline_import_button.click()
        qapp.processEvents()
        assert model.offline_paths == [package]
        assert dialog.title_label.text() == "离线更新"
        assert dialog.latest_version_label.text() == "v1.1.0"
        assert "离线更新包" in dialog.source_label.text()
        assert model.download_calls == 1
        assert dialog.yesButton.isEnabled() is True

        dialog.yesButton.click()
        assert model.apply_calls == 1
        assert "正在重启" in dialog.status_label.text()
        dialog.close()
        parent.close()

    def test_offline_import_cancel_does_not_call_model(
        self, qapp, monkeypatch: pytest.MonkeyPatch
    ):
        model = FakeModel(result=UpdateCheckResult("1.10.12", None))
        self._patch_file_dialog(monkeypatch, "")
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        dialog.offline_import_button.click()
        qapp.processEvents()
        assert model.offline_paths == []
        assert model.download_calls == 0
        dialog.close()
        parent.close()

    def test_offline_prepare_error_is_displayed(
        self, qapp, monkeypatch: pytest.MonkeyPatch, tmp_path
    ):
        model = FakeModel(
            result=UpdateCheckResult("1.10.12", None),
            offline_error=UpdateError("导入离线更新包失败：校验失败"),
        )
        self._patch_file_dialog(monkeypatch, str(tmp_path / "bad.zip"))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        dialog.offline_import_button.click()
        qapp.processEvents()
        assert model.offline_paths == [tmp_path / "bad.zip"]
        assert dialog.title_label.text() == "离线更新"
        assert "导入离线更新包失败" in dialog.status_label.text()
        assert dialog.offline_import_button.isEnabled() is True
        assert dialog.yesButton.isEnabled() is False
        dialog.close()
        parent.close()

    def test_offline_download_error_is_displayed_as_offline(
        self, qapp, monkeypatch: pytest.MonkeyPatch, tmp_path
    ):
        model = FakeModel(
            result=UpdateCheckResult("1.10.12", None),
            offline_result=UpdateCheckResult("1.10.12", _metadata()),
            download_error=UpdateError("下载更新失败：文件校验失败"),
        )
        self._patch_file_dialog(monkeypatch, str(tmp_path / "offline.zip"))
        presenter = UpdatePresenter(model)  # type: ignore[arg-type]
        parent = QWidget()
        dialog = presenter.open(parent)
        qapp.processEvents()
        dialog.offline_import_button.click()
        qapp.processEvents()
        assert dialog.title_label.text() == "离线更新"
        assert "下载更新失败" in dialog.status_label.text()
        assert dialog.yesButton.isEnabled() is False
        dialog.close()
        parent.close()
