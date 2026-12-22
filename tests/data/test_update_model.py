"""UpdateModel 测试：更新源解析、元数据构建、下载与应用委托。"""

from __future__ import annotations

import hashlib
import io
import json
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pytest

import src.model.update_model as update_model_module
from src.core.update_metadata import (
    GiteeFeedInfo,
    UpdateMetadata,
    UpdatePackageAsset,
    UpdateSourceSpec,
)
from src.model.update_model import (
    GITHUB_REPO_URL,
    UPDATE_SOURCE_ENV,
    UpdateError,
    UpdateModel,
)
from src.model.update_sources import UpdateSources


@pytest.fixture(autouse=True)
def disable_default_gitee_source(monkeypatch: pytest.MonkeyPatch):
    """默认用例只走 GitHub 假实现，避免触发真实 Gitee 网络请求。"""
    monkeypatch.setenv("SIMPLEWMS_GITEE_REPO", "")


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
        current_version: str = "1.10.12",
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
        self.http_calls: list[str] = []

    def GithubSource(
        self, repo_url: str, access_token: object = None, prerelease: bool = False
    ) -> object:
        self.github_calls.append((repo_url, access_token, prerelease))
        source = ("github", repo_url)
        return source

    def HttpSource(self, url: str) -> object:
        self.http_calls.append(url)
        return ("http_feed", url)

    def UpdateManager(self, source: object = None) -> FakeUpdateManager:
        self.sources.append(source)
        return self.manager_factory()


def _install_fake(monkeypatch: pytest.MonkeyPatch, fake: FakeVelopack) -> None:
    monkeypatch.setattr(update_model_module, "velopack", fake)


class TestUpdateModel:
    def test_no_update_returns_current_version_without_metadata(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        fake = FakeVelopack(lambda: FakeUpdateManager(None, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        result = UpdateModel().check_for_updates()
        assert result.current_version == "1.10.12"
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
        base = _asset(version="1.10.12", file_name="old-full.nupkg")
        info = FakeUpdateInfo(target, [delta], False, base)
        fake = FakeVelopack(lambda: FakeUpdateManager(info, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        source_dir = tmp_path / "releases"
        monkeypatch.setenv(UPDATE_SOURCE_ENV, str(source_dir))

        result = UpdateModel().check_for_updates()
        metadata = result.metadata
        assert metadata is not None
        assert metadata.current_version == "1.10.12"
        assert metadata.latest_version == "0.1.0"
        assert metadata.release_date == "2026-12-19"
        assert metadata.notes_markdown == "## 更新内容\n\n- 优化性能"
        assert metadata.is_delta is True
        assert metadata.delta_size == 12_345
        assert metadata.download_size == 12_345
        assert metadata.full_size == 500_000
        assert metadata.base_version == "1.10.12"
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
        with pytest.raises(UpdateError, match="不是通过 Velopack 安装"):
            UpdateModel().check_for_updates()
        assert fake.http_calls == []

    def test_check_download_apply_errors_are_wrapped(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        fake = FakeVelopack(
            lambda: FakeUpdateManager(
                info,
                check_error=RuntimeError("Network error: request timed out"),
            )
        )
        _install_fake(monkeypatch, fake)
        with pytest.raises(UpdateError, match="检查更新失败：GitHub API：连接超时"):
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


def _nupkg_bytes(
    version: str = "0.1.0",
    *,
    package_id: str = "Bemake.SimpleWMS",
    delta: bool = False,
    notes: str = "发布日期：2026-12-19\n\n## 更新内容\n\n- 离线更新",
) -> bytes:
    """构造仅用于解析测试的 nupkg（含 nuspec 与最小载荷）。"""
    nuspec = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2010/07/nuspec.xsd">
<metadata>
<id>{package_id}</id>
<title>SimpleWMS</title>
<version>{version}</version>
<releaseNotes><![CDATA[{notes}]]></releaseNotes>
</metadata>
</package>"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{package_id}.nuspec", nuspec)
        if delta:
            archive.writestr("lib/app/data.txt.zsdiff", b"delta payload")
        else:
            archive.writestr("lib/app/data.txt", b"full payload")
    return buffer.getvalue()


def _offline_feed_asset(
    data: bytes,
    *,
    version: str = "0.1.0",
    package_id: str = "Bemake.SimpleWMS",
    asset_type: str = "Full",
    notes: str = "发布日期：2026-12-19\n\n## 更新内容\n\n- 离线更新",
) -> dict[str, object]:
    """根据 mock nupkg 字节生成 feed 资产条目。"""
    suffix = "delta" if asset_type == "Delta" else "full"
    return {
        "PackageId": package_id,
        "Version": version,
        "Type": asset_type,
        "FileName": f"{package_id}-{version}-{suffix}.nupkg",
        "SHA1": hashlib.sha1(data).hexdigest().upper(),
        "SHA256": hashlib.sha256(data).hexdigest().upper(),
        "Size": len(data),
        "NotesMarkdown": notes,
        "NotesHTML": "",
    }


def _write_offline_zip(
    path: Path,
    files: dict[str, bytes],
    assets: list[dict[str, object]],
) -> None:
    """写出带 feed 清单的离线更新包 zip。"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "releases.win.json",
            json.dumps({"Assets": assets}, ensure_ascii=False),
        )
        for name, data in files.items():
            archive.writestr(name, data)


class _RoutingVelopack:
    """按 source 参数路由到不同 UpdateManager 的测试替身。"""

    def __init__(self, managers: dict[object, object]) -> None:
        self.managers = managers
        self.sources: list[object] = []
        self.github_calls: list[tuple[str, object, bool]] = []

    def GithubSource(
        self, repo_url: str, access_token: object = None, prerelease: bool = False
    ) -> object:
        self.github_calls.append((repo_url, access_token, prerelease))
        return ("github", repo_url)

    def HttpSource(self, url: str) -> object:
        return ("http_feed", url)

    def UpdateManager(self, source: object = None) -> object:
        self.sources.append(source)
        return self.managers[source]


class _BlockingManager(FakeUpdateManager):
    """检查阶段阻塞到事件触发或超时的 UpdateManager 替身。"""

    def __init__(
        self,
        release_event: threading.Event,
        update_info: FakeUpdateInfo | None = None,
        *,
        check_error: Exception | None = None,
    ) -> None:
        super().__init__(
            update_info,
            current_version="1.10.12",
            check_error=check_error,
        )
        self.release_event = release_event

    def check_for_updates(self) -> FakeUpdateInfo | None:
        self.release_event.wait(timeout=2.0)
        return super().check_for_updates()


class TestOfflineUpdateModel:
    def _model(self, tmp_path: Path) -> UpdateModel:
        return UpdateModel(
            offline_cache_dir=tmp_path / "offline_cache",
            gitee_cache_dir=tmp_path / "gitee_cache",
        )

    def test_full_offline_zip_prepare_download_and_apply(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        notes = "发布日期：2026-12-19\n\n## 更新内容\n\n- 离线完整包"
        full_data = _nupkg_bytes(version="0.1.0", notes=notes)
        full_name = "Bemake.SimpleWMS-0.1.0-full.nupkg"
        zip_path = tmp_path / "offline-full.zip"
        _write_offline_zip(
            zip_path,
            {full_name: full_data},
            [_offline_feed_asset(full_data, notes=notes)],
        )
        info = FakeUpdateInfo(
            _asset(version="0.1.0", file_name=full_name, size=len(full_data), notes=notes),
            [],
            False,
            None,
        )
        managers: list[FakeUpdateManager] = []

        def factory() -> FakeUpdateManager:
            manager = FakeUpdateManager(info, current_version="1.10.12")
            managers.append(manager)
            return manager

        fake = FakeVelopack(factory)
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)

        result = model.prepare_offline_update(zip_path)
        metadata = result.metadata
        assert result.current_version == "1.10.12"
        assert metadata is not None
        assert metadata.latest_version == "0.1.0"
        assert metadata.release_date == "2026-12-19"
        assert metadata.notes_markdown == "## 更新内容\n\n- 离线完整包"
        assert metadata.is_delta is False
        assert metadata.file_names == (full_name,)
        assert metadata.source == "离线更新包：offline-full.zip"
        assert metadata.full_size == len(full_data)
        assert fake.sources == [str(tmp_path / "offline_cache")]
        assert (tmp_path / "offline_cache" / full_name).is_file()
        assert (tmp_path / "offline_cache" / "releases.win.json").is_file()

        progress: list[int] = []
        model.download_pending_update(progress.append)
        assert progress == [0, 50, 100]
        assert managers[1].downloaded == [info]
        assert list((tmp_path / "offline_cache").iterdir()) == []

        model.apply_pending_update_and_restart()
        assert managers[2].applied == [info]

    def test_delta_only_zip_keeps_full_metadata_for_delta_resolution(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        full_data = _nupkg_bytes(version="0.1.0")
        delta_data = _nupkg_bytes(version="0.1.0", delta=True)
        full_name = "Bemake.SimpleWMS-0.1.0-full.nupkg"
        delta_name = "Bemake.SimpleWMS-0.1.0-delta.nupkg"
        zip_path = tmp_path / "offline-delta.zip"
        _write_offline_zip(
            zip_path,
            {delta_name: delta_data},
            [
                _offline_feed_asset(full_data, asset_type="Full"),
                _offline_feed_asset(delta_data, asset_type="Delta"),
            ],
        )
        info = FakeUpdateInfo(
            _asset(version="0.1.0", file_name=full_name, size=len(full_data)),
            [
                _asset(
                    version="0.1.0",
                    file_name=delta_name,
                    size=len(delta_data),
                    asset_type="Delta",
                )
            ],
            False,
            _asset(version="1.10.12", file_name="old-full.nupkg"),
        )
        fake = FakeVelopack(lambda: FakeUpdateManager(info, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)

        result = model.prepare_offline_update(zip_path)
        metadata = result.metadata
        assert metadata is not None
        assert metadata.is_delta is True
        assert metadata.file_names == (delta_name,)
        assert metadata.delta_size == len(delta_data)
        assert metadata.base_version == "1.10.12"
        staging = tmp_path / "offline_cache"
        assert sorted(child.name for child in staging.iterdir()) == [
            delta_name,
            "releases.win.json",
        ]
        feed = json.loads((staging / "releases.win.json").read_text(encoding="utf-8"))
        assert [asset["Type"] for asset in feed["Assets"]] == ["Full", "Delta"]

    def test_delta_only_without_base_reports_missing_full_package(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        full_data = _nupkg_bytes(version="0.1.0")
        delta_data = _nupkg_bytes(version="0.1.0", delta=True)
        full_name = "Bemake.SimpleWMS-0.1.0-full.nupkg"
        delta_name = "Bemake.SimpleWMS-0.1.0-delta.nupkg"
        zip_path = tmp_path / "offline-delta.zip"
        _write_offline_zip(
            zip_path,
            {delta_name: delta_data},
            [
                _offline_feed_asset(full_data, asset_type="Full"),
                _offline_feed_asset(delta_data, asset_type="Delta"),
            ],
        )
        info = FakeUpdateInfo(
            _asset(version="0.1.0", file_name=full_name, size=len(full_data)),
            [],
            False,
            None,
        )
        fake = FakeVelopack(lambda: FakeUpdateManager(info, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)

        with pytest.raises(UpdateError, match="完整包"):
            model.prepare_offline_update(zip_path)
        assert list((tmp_path / "offline_cache").iterdir()) == []

    def test_checksum_mismatch_is_rejected(
        self, tmp_path: Path
    ):
        full_data = _nupkg_bytes(version="0.1.0")
        full_name = "Bemake.SimpleWMS-0.1.0-full.nupkg"
        asset = _offline_feed_asset(full_data)
        asset["SHA1"] = "00" * 20
        zip_path = tmp_path / "bad-checksum.zip"
        _write_offline_zip(zip_path, {full_name: full_data}, [asset])
        model = self._model(tmp_path)
        with pytest.raises(UpdateError, match="SHA1 校验失败"):
            model.prepare_offline_update(zip_path)

    def test_unsupported_suffix_and_path_traversal_are_rejected(
        self, tmp_path: Path
    ):
        model = self._model(tmp_path)
        bad_suffix = tmp_path / "update.rar"
        bad_suffix.write_bytes(b"not a package")
        with pytest.raises(UpdateError, match="不支持的离线更新包格式"):
            model.prepare_offline_update(bad_suffix)

        traversal = tmp_path / "traversal.zip"
        with zipfile.ZipFile(traversal, "w") as archive:
            archive.writestr("../evil.nupkg", b"payload")
        with pytest.raises(UpdateError, match="非法路径"):
            model.prepare_offline_update(traversal)

    def test_zip_without_manifest_synthesizes_feed_from_nupkg(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        notes = "发布日期：2026-12-19\n\n## 更新内容\n\n- 无清单压缩包"
        full_data = _nupkg_bytes(version="0.1.0", notes=notes)
        full_name = "Bemake.SimpleWMS-0.1.0-full.nupkg"
        zip_path = tmp_path / "no-feed.zip"
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("renamed.nupkg", full_data)
        info = FakeUpdateInfo(
            _asset(version="0.1.0", file_name=full_name, size=len(full_data), notes=notes),
            [],
            False,
            None,
        )
        fake = FakeVelopack(lambda: FakeUpdateManager(info, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)

        result = model.prepare_offline_update(zip_path)
        assert result.metadata is not None
        assert result.metadata.release_date == "2026-12-19"
        staging = tmp_path / "offline_cache"
        assert (staging / full_name).is_file()
        feed = json.loads((staging / "releases.win.json").read_text(encoding="utf-8"))
        asset = feed["Assets"][0]
        assert asset["PackageId"] == "Bemake.SimpleWMS"
        assert asset["Version"] == "0.1.0"
        assert asset["Type"] == "Full"
        assert asset["SHA256"] == hashlib.sha256(full_data).hexdigest().upper()

    def test_raw_nupkg_full_and_delta_import(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        notes = "发布日期：2026-12-19\n\n## 更新内容\n\n- 单包导入"
        full_data = _nupkg_bytes(version="0.1.0", notes=notes)
        full_path = tmp_path / "app-full.nupkg"
        full_path.write_bytes(full_data)
        full_info = FakeUpdateInfo(
            _asset(version="0.1.0", file_name="Bemake.SimpleWMS-0.1.0-full.nupkg", notes=notes),
            [],
            False,
            None,
        )
        fake = FakeVelopack(lambda: FakeUpdateManager(full_info, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)
        result = model.prepare_offline_update(full_path)
        assert result.metadata is not None
        assert result.metadata.source == "离线更新包：app-full.nupkg"
        staging = tmp_path / "offline_cache"
        feed = json.loads((staging / "releases.win.json").read_text(encoding="utf-8"))
        assert len(feed["Assets"]) == 1
        assert feed["Assets"][0]["Type"] == "Full"
        assert feed["Assets"][0]["SHA256"] == hashlib.sha256(full_data).hexdigest().upper()

        delta_data = _nupkg_bytes(version="0.2.0", delta=True)
        delta_path = tmp_path / "app-delta.nupkg"
        delta_path.write_bytes(delta_data)
        delta_name = "Bemake.SimpleWMS-0.2.0-delta.nupkg"
        delta_info = FakeUpdateInfo(
            _asset(version="0.2.0", file_name="Bemake.SimpleWMS-0.2.0-full.nupkg"),
            [
                _asset(
                    version="0.2.0",
                    file_name=delta_name,
                    size=len(delta_data),
                    asset_type="Delta",
                )
            ],
            False,
            _asset(version="1.10.12", file_name="old-full.nupkg"),
        )
        fake = FakeVelopack(lambda: FakeUpdateManager(delta_info, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)
        result = model.prepare_offline_update(delta_path)
        assert result.metadata is not None
        assert result.metadata.is_delta is True
        feed = json.loads((staging / "releases.win.json").read_text(encoding="utf-8"))
        assert [asset["Type"] for asset in feed["Assets"]] == ["Full", "Delta"]
        assert feed["Assets"][0]["Size"] == 0
        assert feed["Assets"][1]["SHA1"] == hashlib.sha1(delta_data).hexdigest().upper()
        assert (staging / delta_name).is_file()

    def test_offline_same_version_reports_no_update(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        full_data = _nupkg_bytes(version="1.10.12")
        full_name = "Bemake.SimpleWMS-1.10.12-full.nupkg"
        zip_path = tmp_path / "same-version.zip"
        _write_offline_zip(
            zip_path,
            {full_name: full_data},
            [_offline_feed_asset(full_data, version="1.10.12")],
        )
        fake = FakeVelopack(lambda: FakeUpdateManager(None, current_version="1.10.12"))
        _install_fake(monkeypatch, fake)
        model = self._model(tmp_path)
        with pytest.raises(UpdateError, match="不高于当前版本"):
            model.prepare_offline_update(zip_path)


class TestMultiSourceUpdateModel:
    def _model(
        self,
        tmp_path: Path,
        sources: list[UpdateSourceSpec],
        *,
        timeout: float = 5.0,
    ) -> UpdateModel:
        return UpdateModel(
            sources=sources,
            offline_cache_dir=tmp_path / "offline",
            gitee_cache_dir=tmp_path / "gitee",
            check_timeout_sec=timeout,
        )

    def test_first_successful_source_wins_without_waiting_slow_source(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        release_event = threading.Event()
        fast_manager = FakeUpdateManager(info, current_version="1.10.12")
        slow_manager = _BlockingManager(
            release_event,
            check_error=RuntimeError("slow network"),
        )
        fake = _RoutingVelopack(
            {"http://slow": slow_manager, "http://fast": fast_manager}
        )
        _install_fake(monkeypatch, fake)  # type: ignore[arg-type]
        sources = [
            UpdateSourceSpec("http", "慢源：http://slow", "http://slow"),
            UpdateSourceSpec("http", "快源：http://fast", "http://fast"),
        ]
        model = self._model(tmp_path, sources, timeout=5.0)
        started = time.monotonic()
        try:
            result = model.check_for_updates()
        finally:
            release_event.set()
        elapsed = time.monotonic() - started
        assert result.metadata is not None
        assert result.metadata.source == "快源：http://fast"
        assert elapsed < 1.0

    def test_failed_source_falls_back_to_other_source(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        bad_manager = FakeUpdateManager(
            None,
            current_version="1.10.12",
            check_error=RuntimeError("network down"),
        )
        good_manager = FakeUpdateManager(info, current_version="1.10.12")
        fake = _RoutingVelopack(
            {"http://bad": bad_manager, "http://good": good_manager}
        )
        _install_fake(monkeypatch, fake)  # type: ignore[arg-type]
        sources = [
            UpdateSourceSpec("http", "坏源：http://bad", "http://bad"),
            UpdateSourceSpec("http", "好源：http://good", "http://good"),
        ]
        model = self._model(tmp_path, sources)
        result = model.check_for_updates()
        assert result.metadata is not None
        assert result.metadata.source == "好源：http://good"

    def test_all_sources_fail_reports_distinct_errors(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        fake = _RoutingVelopack(
            {
                "http://a": FakeUpdateManager(
                    None,
                    current_version="1.10.12",
                    check_error=RuntimeError(
                        "Network error: Http error: http status: 403"
                    ),
                ),
                "http://b": FakeUpdateManager(
                    None,
                    current_version="1.10.12",
                    check_error=RuntimeError("Network error: request timed out"),
                ),
            }
        )
        _install_fake(monkeypatch, fake)  # type: ignore[arg-type]
        model = self._model(
            tmp_path,
            [
                UpdateSourceSpec("http", "源 A", "http://a"),
                UpdateSourceSpec("http", "源 B", "http://b"),
            ],
        )
        with pytest.raises(UpdateError) as error_info:
            model.check_for_updates()
        message = str(error_info.value)
        assert "源 A" in message
        assert "HTTP 403" in message
        assert "源 B" in message
        assert "连接超时" in message

    def test_github_api_failure_falls_back_to_feed_direct_url(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        info = FakeUpdateInfo(_asset(), [], False, None)
        calls: list[object] = []

        class FallbackVelopack:
            def GithubSource(
                self,
                repo_url: str,
                access_token: object = None,
                prerelease: bool = False,
            ) -> object:
                return ("github", repo_url)

            def HttpSource(self, url: str) -> object:
                return ("http_feed", url)

            def UpdateManager(self, source: object = None) -> FakeUpdateManager:
                calls.append(source)
                if isinstance(source, tuple) and source[0] == "github":
                    return FakeUpdateManager(
                        info,
                        current_version="1.10.12",
                        check_error=RuntimeError(
                            "Network error: Http error: http status: 403"
                        ),
                    )
                return FakeUpdateManager(info, current_version="1.10.12")

        fake = FallbackVelopack()
        _install_fake(monkeypatch, fake)  # type: ignore[arg-type]
        model = UpdateModel(
            sources=[
                UpdateSourceSpec("github", f"GitHub：{GITHUB_REPO_URL}", GITHUB_REPO_URL)
            ],
            offline_cache_dir=tmp_path / "offline",
            gitee_cache_dir=tmp_path / "gitee",
        )

        result = model.check_for_updates()
        assert result.metadata is not None
        assert result.metadata.source == f"GitHub：{GITHUB_REPO_URL}"
        expected_feed = (
            f"{GITHUB_REPO_URL}/releases/latest/download"
        )
        assert calls[0] == ("github", GITHUB_REPO_URL)
        assert calls[1] == ("http_feed", expected_feed)

        model.download_pending_update()
        assert calls[-1] == ("http_feed", expected_feed)

    def test_github_api_and_feed_failure_reports_both_reasons(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        class FailingVelopack:
            def GithubSource(
                self,
                repo_url: str,
                access_token: object = None,
                prerelease: bool = False,
            ) -> object:
                return ("github", repo_url)

            def HttpSource(self, url: str) -> object:
                return ("http_feed", url)

            def UpdateManager(self, source: object = None) -> FakeUpdateManager:
                if isinstance(source, tuple) and source[0] == "http_feed":
                    return FakeUpdateManager(
                        None,
                        current_version="1.10.12",
                        check_error=RuntimeError(
                            "Network error: Http error: http status: 404"
                        ),
                    )
                return FakeUpdateManager(
                    None,
                    current_version="1.10.12",
                    check_error=RuntimeError(
                        "Network error: Http error: http status: 403"
                    ),
                )

        fake = FailingVelopack()
        _install_fake(monkeypatch, fake)  # type: ignore[arg-type]
        model = UpdateModel(
            sources=[
                UpdateSourceSpec("github", f"GitHub：{GITHUB_REPO_URL}", GITHUB_REPO_URL)
            ],
            offline_cache_dir=tmp_path / "offline",
            gitee_cache_dir=tmp_path / "gitee",
        )
        with pytest.raises(UpdateError) as error_info:
            model.check_for_updates()
        message = str(error_info.value)
        assert "GitHub API" in message
        assert "HTTP 403" in message
        assert "feed 直链" in message
        assert "HTTP 404" in message

    def test_parallel_check_timeout_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        event = threading.Event()
        fake = _RoutingVelopack(
            {
                "http://a": _BlockingManager(event),
                "http://b": _BlockingManager(event),
            }
        )
        _install_fake(monkeypatch, fake)  # type: ignore[arg-type]
        model = self._model(
            tmp_path,
            [
                UpdateSourceSpec("http", "源 A", "http://a"),
                UpdateSourceSpec("http", "源 B", "http://b"),
            ],
            timeout=0.05,
        )
        try:
            with pytest.raises(UpdateError, match="超时"):
                model.check_for_updates()
        finally:
            event.set()

    def test_gitee_source_check_download_and_cleanup(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        full_data = _nupkg_bytes(version="0.1.0")
        delta_data = _nupkg_bytes(version="0.1.0", delta=True)
        full_name = "Bemake.SimpleWMS-0.1.0-full.nupkg"
        delta_name = "Bemake.SimpleWMS-0.1.0-delta.nupkg"
        staging = tmp_path / "gitee"
        staging.mkdir()
        feed_path = staging / "releases.win.json"
        feed_path.write_text("{}", encoding="utf-8")
        feed = GiteeFeedInfo(
            staging_dir=staging,
            feed_path=feed_path,
            asset_urls={delta_name: "https://gitee.com/x/y/releases/download/v/"},
        )
        monkeypatch.setattr(
            UpdateSources,
            "fetch_gitee_feed",
            staticmethod(lambda repo, staging_dir: feed),
        )
        download_calls: list[list[UpdatePackageAsset]] = []

        def fake_download(
            feed_obj: GiteeFeedInfo,
            assets: list[UpdatePackageAsset],
            progress_callback=None,
        ) -> None:
            download_calls.append(list(assets))
            for asset in assets:
                (feed_obj.staging_dir / asset.file_name).write_bytes(b"pkg")
                if progress_callback is not None:
                    progress_callback(50)

        monkeypatch.setattr(
            UpdateSources,
            "download_gitee_packages",
            staticmethod(fake_download),
        )
        info = FakeUpdateInfo(
            _asset(version="0.1.0", file_name=full_name, size=len(full_data)),
            [
                _asset(
                    version="0.1.0",
                    file_name=delta_name,
                    size=len(delta_data),
                    asset_type="Delta",
                )
            ],
            False,
            _asset(version="1.10.12", file_name="old-full.nupkg"),
        )
        managers: list[FakeUpdateManager] = []

        def factory() -> FakeUpdateManager:
            manager = FakeUpdateManager(info, current_version="1.10.12")
            managers.append(manager)
            return manager

        fake = FakeVelopack(factory)
        _install_fake(monkeypatch, fake)
        source = UpdateSourceSpec(
            "gitee", "Gitee：https://gitee.com/x/y", "https://gitee.com/x/y"
        )
        model = self._model(tmp_path, [source])

        result = model.check_for_updates()
        assert result.metadata is not None
        assert result.metadata.source == "Gitee：https://gitee.com/x/y"
        assert result.metadata.is_delta is True

        progress: list[int] = []
        model.download_pending_update(progress.append)
        assert download_calls == [
            [
                UpdatePackageAsset(
                    file_name=delta_name,
                    size=len(delta_data),
                    sha1="SHA1",
                    sha256="FULLSHA256",
                )
            ]
        ]
        assert progress[-1] == 100
        assert managers[1].downloaded == [info]
        assert list(staging.iterdir()) == []

        model.apply_pending_update_and_restart()
        assert managers[2].applied == [info]
