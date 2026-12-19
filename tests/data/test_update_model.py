"""UpdateModel 测试：更新源解析、元数据构建、下载与应用委托。"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

import src.model.update_model as update_model_module
from src.core.update_metadata import UpdateMetadata
from src.model.update_model import (
    GITHUB_REPO_URL,
    UPDATE_SOURCE_ENV,
    UpdateError,
    UpdateModel,
)


@dataclass
class FakeAsset:
    PackageId: str
    Version: str
    Type: str
    FileName: str
    SHA1: str
    SHA256: str
    Size: int
    NotesMarkdown: str
    NotesHtml: str = ""


@dataclass
class FakeUpdateInfo:
    TargetFullRelease: FakeAsset
    DeltasToTarget: list[FakeAsset]
    IsDowngrade: bool
    BaseRelease: FakeAsset | None = None


def _asset(
    version: str = "0.1.0",
    *,
    size: int = 100_000,
    file_name: str = "Bemake.SimpleWMS-0.1.0-full.nupkg",
    sha256: str = "FULLSHA256",
    notes: str = "发布日期：2026-12-19\n\n## 更新内容\n\n- 新增功能",
    asset_type: str = "Full",
) -> FakeAsset:
    return FakeAsset(
        PackageId="Bemake.SimpleWMS",
        Version=version,
        Type=asset_type,
        FileName=file_name,
        SHA1="SHA1",
        SHA256=sha256,
        Size=size,
        NotesMarkdown=notes,
    )


class FakeUpdateManager:
    def __init__(
        self,
        update_info: FakeUpdateInfo | None,
        *,
        current_version: str = "0.0.9",
        init_error: Exception | None = None,
        check_error: Exception | None = None,
        download_error: Exception | None = None,
        apply_error: Exception | None = None,
    ) -> None:
        self.update_info = update_info
        self.current_version = current_version
        self.init_error = init_error
        self.check_error = check_error
        self.download_error = download_error
        self.apply_error = apply_error
        self.downloaded: list[FakeUpdateInfo] = []
        self.applied: list[FakeUpdateInfo] = []

    def get_current_version(self) -> str:
        if self.init_error is not None:
            raise self.init_error
        return self.current_version

    def check_for_updates(self) -> FakeUpdateInfo | None:
        if self.check_error is not None:
            raise self.check_error
        return self.update_info

    def download_updates(
        self, update_info: FakeUpdateInfo, progress_callback=None
    ) -> None:
        if self.download_error is not None:
            raise self.download_error
        self.downloaded.append(update_info)
        if progress_callback is not None:
            progress_callback(0)
            progress_callback(50)
            progress_callback(100)

    def apply_updates_and_restart(self, update_info: FakeUpdateInfo) -> None:
        if self.apply_error is not None:
            raise self.apply_error
        self.applied.append(update_info)


class FakeVelopack:
    def __init__(self, manager_factory) -> None:
        self.manager_factory = manager_factory
        self.sources: list[object] = []
        self.github_calls: list[tuple[str, object, bool]] = []

    def GithubSource(
        self, repo_url: str, access_token: object = None, prerelease: bool = False
    ) -> object:
        self.github_calls.append((repo_url, access_token, prerelease))
        source = ("github", repo_url)
        return source

    def UpdateManager(self, source: object = None) -> FakeUpdateManager:
        self.sources.append(source)
        return self.manager_factory()


def _install_fake(monkeypatch: pytest.MonkeyPatch, fake: FakeVelopack) -> None:
    monkeypatch.setattr(update_model_module, "velopack", fake)


class TestUpdateModel:
    def test_no_update_returns_current_version_without_metadata(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        fake = FakeVelopack(lambda: FakeUpdateManager(None, current_version="0.0.9"))
        _install_fake(monkeypatch, fake)
        result = UpdateModel().check_for_updates()
        assert result.current_version == "0.0.9"
        assert result.metadata is None
        assert fake.github_calls == [(GITHUB_REPO_URL, None, False)]

    def test_delta_metadata_uses_deltas_size_and_cleans_notes(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path
    ):
        target = _asset(
            size=500_000,
            notes="发布日期：2026-12-19\n\n## 更新内容\n\n- 优化性能",
        )
        delta = _asset(
            size=12_345,
            file_name="Bemake.SimpleWMS-0.1.0-delta.nupkg",
            sha256="DELTASHA256",
            asset_type="Delta",
        )
        base = _asset(version="0.0.9", file_name="old-full.nupkg")
        info = FakeUpdateInfo(target, [delta], False, base)
        fake = FakeVelopack(lambda: FakeUpdateManager(info, current_version="0.0.9"))
        _install_fake(monkeypatch, fake)
        source_dir = tmp_path / "releases"
        monkeypatch.setenv(UPDATE_SOURCE_ENV, str(source_dir))

        result = UpdateModel().check_for_updates()
        metadata = result.metadata
        assert metadata is not None
        assert metadata.current_version == "0.0.9"
        assert metadata.latest_version == "0.1.0"
        assert metadata.release_date == "2026-12-19"
        assert metadata.notes_markdown == "## 更新内容\n\n- 优化性能"
        assert metadata.is_delta is True
        assert metadata.delta_size == 12_345
        assert metadata.download_size == 12_345
        assert metadata.full_size == 500_000
        assert metadata.base_version == "0.0.9"
        assert metadata.package_id == "Bemake.SimpleWMS"
        assert metadata.file_names == ("Bemake.SimpleWMS-0.1.0-delta.nupkg",)
        assert metadata.sha256 == "DELTASHA256"
        assert "本地更新源" in metadata.source
        assert fake.sources == [str(source_dir)]

    def test_no_delta_falls_back_to_full_package(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        target = _asset(size=500_000)
        info = FakeUpdateInfo(target, [], False, None)
        fake = FakeVelopack(lambda: FakeUpdateManager(info))
        _install_fake(monkeypatch, fake)

        metadata = UpdateModel().check_for_updates().metadata
        assert metadata is not None
        assert metadata.is_delta is False
        assert metadata.delta_size is None
        assert metadata.download_size == 500_000
        assert metadata.base_version is None
        assert metadata.file_names == ("Bemake.SimpleWMS-0.1.0-full.nupkg",)
        assert metadata.sha256 == "FULLSHA256"

    def test_downgrade_ignores_delta(self, monkeypatch: pytest.MonkeyPatch):
        target = _asset()
        delta = _asset(asset_type="Delta", size=100)
        info = FakeUpdateInfo(target, [delta], True, None)
        fake = FakeVelopack(lambda: FakeUpdateManager(info))
        _install_fake(monkeypatch, fake)

        metadata = UpdateModel().check_for_updates().metadata
        assert metadata is not None
        assert metadata.is_delta is False
        assert metadata.download_size == 100_000

    def test_notes_without_date_is_unknown(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        target = _asset(notes="- 只有更新条目")
        info = FakeUpdateInfo(target, [], False, None)
        fake = FakeVelopack(lambda: FakeUpdateManager(info))
        _install_fake(monkeypatch, fake)

        metadata = UpdateModel().check_for_updates().metadata
        assert metadata is not None
        assert metadata.release_date == "未知"
        assert metadata.notes_markdown == "- 只有更新条目"

    def test_http_source_override_uses_custom_url(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        fake = FakeVelopack(lambda: FakeUpdateManager(info))
        _install_fake(monkeypatch, fake)
        monkeypatch.setenv(UPDATE_SOURCE_ENV, "http://127.0.0.1:8080/updates")

        metadata = UpdateModel().check_for_updates().metadata
        assert metadata is not None
        assert "自定义更新源" in metadata.source
        assert fake.sources == ["http://127.0.0.1:8080/updates"]

    def test_download_and_apply_delegate_to_pending_info(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        managers: list[FakeUpdateManager] = []

        def factory() -> FakeUpdateManager:
            manager = FakeUpdateManager(info)
            managers.append(manager)
            return manager

        fake = FakeVelopack(factory)
        _install_fake(monkeypatch, fake)
        model = UpdateModel()
        model.check_for_updates()

        progress: list[int] = []
        model.download_pending_update(progress.append)
        assert progress == [0, 50, 100]
        assert len(managers) == 2
        assert managers[1].downloaded == [info]

        model.apply_pending_update_and_restart()
        assert len(managers) == 3
        assert managers[2].applied == [info]

    def test_download_and_apply_before_check_raise(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        fake = FakeVelopack(lambda: FakeUpdateManager(None))
        _install_fake(monkeypatch, fake)
        model = UpdateModel()
        with pytest.raises(UpdateError, match="请先检查更新"):
            model.download_pending_update()
        with pytest.raises(UpdateError, match="请先检查并下载更新"):
            model.apply_pending_update_and_restart()

    def test_not_installed_manager_error_is_wrapped(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        def broken_factory() -> FakeUpdateManager:
            raise RuntimeError("NotInstalled: Update.exe missing")

        fake = FakeVelopack(broken_factory)
        _install_fake(monkeypatch, fake)
        with pytest.raises(UpdateError, match="Velopack"):
            UpdateModel().check_for_updates()

    def test_check_download_apply_errors_are_wrapped(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        fake = FakeVelopack(
            lambda: FakeUpdateManager(
                info,
                check_error=RuntimeError("network down"),
            )
        )
        _install_fake(monkeypatch, fake)
        with pytest.raises(UpdateError, match="检查更新失败"):
            UpdateModel().check_for_updates()

        fake = FakeVelopack(
            lambda: FakeUpdateManager(info, download_error=RuntimeError("io error"))
        )
        _install_fake(monkeypatch, fake)
        model = UpdateModel()
        model.check_for_updates()
        with pytest.raises(UpdateError, match="下载更新失败"):
            model.download_pending_update()

        fake = FakeVelopack(
            lambda: FakeUpdateManager(info, apply_error=RuntimeError("apply failed"))
        )
        _install_fake(monkeypatch, fake)
        model = UpdateModel()
        model.check_for_updates()
        with pytest.raises(UpdateError, match="应用更新失败"):
            model.apply_pending_update_and_restart()


class TestUpdateMetadataFormatting:
    def test_format_size_units(self):
        assert UpdateMetadata.format_size(512) == "512 B"
        assert UpdateMetadata.format_size(2048) == "2.0 KB"
        assert UpdateMetadata.format_size(5 * 1024 * 1024) == "5.00 MB"
