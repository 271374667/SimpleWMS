"""UpdateSources 测试：更新源解析、Gitee feed 读取与更新包下载校验。"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest

from src.core.update_metadata import GiteeFeedInfo, UpdatePackageAsset
from src.model.update_sources import (
    DEFAULT_GITEE_REPO_URL,
    GITEE_REPO_ENV,
    UPDATE_SOURCE_ENV,
    UpdateSources,
)


class TestResolveSources:
    def test_default_returns_github_and_gitee(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.delenv(UPDATE_SOURCE_ENV, raising=False)
        monkeypatch.delenv(GITEE_REPO_ENV, raising=False)
        specs = UpdateSources.resolve_sources()
        assert [spec.kind for spec in specs] == ["github", "gitee"]
        assert specs[0].display_name.startswith("GitHub：")
        assert specs[1].value == DEFAULT_GITEE_REPO_URL

    def test_empty_gitee_env_disables_gitee(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.delenv(UPDATE_SOURCE_ENV, raising=False)
        monkeypatch.setenv(GITEE_REPO_ENV, "")
        specs = UpdateSources.resolve_sources()
        assert [spec.kind for spec in specs] == ["github"]

    def test_gitee_env_accepts_owner_repo(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.delenv(UPDATE_SOURCE_ENV, raising=False)
        monkeypatch.setenv(GITEE_REPO_ENV, "someone/mirror")
        specs = UpdateSources.resolve_sources()
        assert specs[-1].kind == "gitee"
        assert specs[-1].value == "https://gitee.com/someone/mirror"

    def test_single_source_override_http_and_local(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv(UPDATE_SOURCE_ENV, "http://127.0.0.1:8080/updates")
        specs = UpdateSources.resolve_sources()
        assert len(specs) == 1
        assert specs[0].kind == "http"
        assert "自定义更新源" in specs[0].display_name

        monkeypatch.setenv(UPDATE_SOURCE_ENV, r"C:\updates")
        specs = UpdateSources.resolve_sources()
        assert len(specs) == 1
        assert specs[0].kind == "local"
        assert "本地更新源" in specs[0].display_name

    def test_canonicalize_gitee_repo_variants(self):
        assert (
            UpdateSources.canonicalize_gitee_repo(
                "https://gitee.com/owner/repo.git"
            )
            == "https://gitee.com/owner/repo"
        )
        assert (
            UpdateSources.canonicalize_gitee_repo("gitee.com/owner/repo/")
            == "https://gitee.com/owner/repo"
        )
        assert (
            UpdateSources.canonicalize_gitee_repo("owner/repo")
            == "https://gitee.com/owner/repo"
        )
        with pytest.raises(ValueError, match="格式无效"):
            UpdateSources.canonicalize_gitee_repo("only-owner")


class TestGiteeFeedAndDownload:
    def test_fetch_feed_reads_manifest_and_attach_files(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        feed_payload = {
            "Assets": [
                {
                    "PackageId": "PythonImporter.SimpleWMS",
                    "Version": "1.0.1",
                    "Type": "Full",
                    "FileName": "app-full.nupkg",
                    "SHA1": "AA",
                    "Size": 10,
                }
            ]
        }
        feed_bytes = json.dumps(feed_payload, ensure_ascii=False).encode("utf-8")
        latest_payload = {"id": 9, "assets": []}
        attachments = [
            {
                "name": "releases.win.json",
                "browser_download_url": (
                    "https://gitee.com/owner/repo/releases/download/v1/"
                    "releases.win.json"
                ),
            },
            {"id": 7, "name": "app-full.nupkg"},
        ]
        monkeypatch.delenv("SIMPLEWMS_GITEE_TOKEN", raising=False)
        monkeypatch.delenv("GITEE_TOKEN", raising=False)
        monkeypatch.delenv("GITEE_ACCESS_TOKEN", raising=False)

        def fake_open(url: str, timeout: float) -> io.BytesIO:
            if "/releases/latest" in url:
                return io.BytesIO(json.dumps(latest_payload).encode("utf-8"))
            if "/attach_files" in url and url.endswith("/attach_files"):
                return io.BytesIO(json.dumps(attachments).encode("utf-8"))
            if url.endswith("releases.win.json"):
                return io.BytesIO(feed_bytes)
            raise AssertionError(f"未预期的请求地址：{url}")

        monkeypatch.setattr(
            UpdateSources, "_open_url", staticmethod(fake_open)
        )
        staging = tmp_path / "gitee"
        info = UpdateSources.fetch_gitee_feed(
            "https://gitee.com/owner/repo", staging
        )
        assert info.feed_path.read_bytes() == feed_bytes
        assert set(info.asset_urls) == {"releases.win.json", "app-full.nupkg"}
        assert info.asset_urls["app-full.nupkg"].endswith(
            "/releases/9/attach_files/7/download"
        )

    def test_fetch_feed_missing_manifest_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        latest_payload = {
            "id": 9,
            "assets": [
                {
                    "name": "app-full.nupkg",
                    "browser_download_url": "https://gitee.com/owner/repo/file",
                }
            ],
        }

        def fake_open(url: str, timeout: float) -> io.BytesIO:
            if "/attach_files" in url:
                return io.BytesIO(b"[]")
            assert "/releases/latest" in url
            return io.BytesIO(json.dumps(latest_payload).encode("utf-8"))

        monkeypatch.setattr(
            UpdateSources, "_open_url", staticmethod(fake_open)
        )
        with pytest.raises(ValueError, match="缺少 releases.win.json"):
            UpdateSources.fetch_gitee_feed(
                "owner/repo", tmp_path / "gitee"
            )

    def test_download_packages_verifies_hash_and_reports_progress(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        staging = tmp_path / "gitee"
        staging.mkdir()
        feed_path = staging / "releases.win.json"
        feed_path.write_text("{}", encoding="utf-8")
        payload = b"package-bytes"
        feed = GiteeFeedInfo(
            staging_dir=staging,
            feed_path=feed_path,
            asset_urls={"app-full.nupkg": "https://gitee.com/download"},
        )

        def fake_open(url: str, timeout: float) -> io.BytesIO:
            assert url == "https://gitee.com/download"
            return io.BytesIO(payload)

        monkeypatch.setattr(
            UpdateSources, "_open_url", staticmethod(fake_open)
        )
        asset = UpdatePackageAsset(
            file_name="app-full.nupkg",
            size=len(payload),
            sha1=hashlib.sha1(payload).hexdigest().upper(),
            sha256=hashlib.sha256(payload).hexdigest().upper(),
        )
        progress: list[int] = []
        UpdateSources.download_gitee_packages(feed, [asset], progress.append)
        assert (staging / "app-full.nupkg").read_bytes() == payload
        assert progress[0] == 0
        assert progress[-1] == 100

    def test_download_packages_checksum_failure_removes_file(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        staging = tmp_path / "gitee"
        staging.mkdir()
        feed_path = staging / "releases.win.json"
        feed_path.write_text("{}", encoding="utf-8")
        payload = b"package-bytes"
        feed = GiteeFeedInfo(
            staging_dir=staging,
            feed_path=feed_path,
            asset_urls={"app-full.nupkg": "https://gitee.com/download"},
        )

        def fake_open(url: str, timeout: float) -> io.BytesIO:
            return io.BytesIO(payload)

        monkeypatch.setattr(
            UpdateSources, "_open_url", staticmethod(fake_open)
        )
        asset = UpdatePackageAsset(
            file_name="app-full.nupkg",
            size=len(payload),
            sha1="",
            sha256="00" * 32,
        )
        with pytest.raises(ValueError, match="SHA256 校验失败"):
            UpdateSources.download_gitee_packages(feed, [asset])
        assert not (staging / "app-full.nupkg").exists()

    def test_download_packages_network_error_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        staging = tmp_path / "gitee"
        staging.mkdir()
        feed_path = staging / "releases.win.json"
        feed_path.write_text("{}", encoding="utf-8")
        feed = GiteeFeedInfo(
            staging_dir=staging,
            feed_path=feed_path,
            asset_urls={"app-full.nupkg": "https://gitee.com/download"},
        )

        def broken_open(url: str, timeout: float) -> io.BytesIO:
            raise OSError("connection reset")

        monkeypatch.setattr(
            UpdateSources, "_open_url", staticmethod(broken_open)
        )
        asset = UpdatePackageAsset(file_name="app-full.nupkg")
        with pytest.raises(ValueError, match="下载更新包失败"):
            UpdateSources.download_gitee_packages(feed, [asset])


class TestGiteeSplitPackages:
    def test_download_reassembles_split_parts_in_order(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        staging = tmp_path / "gitee"
        staging.mkdir()
        feed_path = staging / "releases.win.json"
        feed_path.write_text("{}", encoding="utf-8")
        payload = b"first-part-second-part"
        feed = GiteeFeedInfo(
            staging_dir=staging,
            feed_path=feed_path,
            asset_urls={
                "app-full.nupkg.part002": "https://gitee.com/part2",
                "app-full.nupkg.part001": "https://gitee.com/part1",
            },
        )
        part_data = {
            "https://gitee.com/part1": b"first-part-",
            "https://gitee.com/part2": b"second-part",
        }

        def fake_open(url: str, timeout: float) -> io.BytesIO:
            return io.BytesIO(part_data[url])

        monkeypatch.setattr(
            UpdateSources, "_open_url", staticmethod(fake_open)
        )
        asset = UpdatePackageAsset(
            file_name="app-full.nupkg",
            size=len(payload),
            sha1=hashlib.sha1(payload).hexdigest().upper(),
            sha256=hashlib.sha256(payload).hexdigest().upper(),
        )
        progress: list[int] = []
        UpdateSources.download_gitee_packages(feed, [asset], progress.append)
        assert (staging / "app-full.nupkg").read_bytes() == payload
        assert progress[0] == 0
        assert progress[-1] == 100
        assert not (staging / "app-full.nupkg.part").exists()

    def test_download_rejects_incomplete_split_parts(
        self, tmp_path: Path
    ):
        staging = tmp_path / "gitee"
        staging.mkdir()
        feed_path = staging / "releases.win.json"
        feed_path.write_text("{}", encoding="utf-8")
        feed = GiteeFeedInfo(
            staging_dir=staging,
            feed_path=feed_path,
            asset_urls={
                "app-full.nupkg.part001": "https://gitee.com/part1",
                "app-full.nupkg.part003": "https://gitee.com/part3",
            },
        )
        asset = UpdatePackageAsset(file_name="app-full.nupkg")
        with pytest.raises(ValueError, match="分卷不完整"):
            UpdateSources.download_gitee_packages(feed, [asset])


class TestDescribeNetworkError:
    def test_http_status_errors_are_distinguished(self):
        import urllib.error

        not_found = urllib.error.HTTPError(
            "https://example.com", 404, "Not Found", {}, None
        )
        forbidden = urllib.error.HTTPError(
            "https://example.com", 403, "Forbidden", {}, None
        )
        assert "HTTP 404" in UpdateSources.describe_network_error(not_found)
        assert "资源不存在" in UpdateSources.describe_network_error(not_found)
        assert "HTTP 403" in UpdateSources.describe_network_error(forbidden)
        assert "限流" in UpdateSources.describe_network_error(forbidden)

    def test_timeout_tls_reset_and_dns_are_distinguished(self):
        import socket
        import ssl

        assert (
            UpdateSources.describe_network_error(TimeoutError()) == "请求超时"
        )
        assert (
            UpdateSources.describe_network_error(ssl.SSLError("bad handshake"))
            == "TLS/SSL 握手失败"
        )
        assert (
            UpdateSources.describe_network_error(ConnectionResetError())
            == "连接被重置"
        )
        assert (
            UpdateSources.describe_network_error(socket.gaierror())
            == "域名解析失败"
        )

    def test_velopack_error_text_is_classified(self):
        assert "HTTP 403" in UpdateSources.describe_network_error(
            RuntimeError("Network error: Http error: http status: 403")
        )
        assert (
            UpdateSources.describe_network_error(
                RuntimeError("Network error: request timed out")
            )
            == "连接超时"
        )
        assert "TLS/SSL" in UpdateSources.describe_network_error(
            RuntimeError("error sending request: [ASN1: NOT_ENOUGH_DATA]")
        )
