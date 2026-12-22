"""发布脚本 Gitee 上传计划测试。"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_release_module() -> types.ModuleType:
    """从 scripts/release.py 加载发布脚本模块。"""
    module_name = "simplewms_release_gitee_script"
    if module_name in sys.modules:
        return sys.modules[module_name]
    spec = importlib.util.spec_from_file_location(
        module_name, ROOT_DIR / "scripts" / "release.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_parse_gitee_repo_variants():
    release = _load_release_module()
    assert release.parse_gitee_repo(
        "https://gitee.com/sun-programing/simple-wms.git"
    ) == ("sun-programing", "simple-wms")
    assert release.parse_gitee_repo("gitee.com/owner/repo/") == (
        "owner",
        "repo",
    )
    assert release.parse_gitee_repo("owner/repo") == ("owner", "repo")


def test_build_gitee_upload_parts_only_msi_delta_and_feed(tmp_path: Path):
    release = _load_release_module()
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    (release_dir / "releases.win.json").write_text(
        json.dumps({"Assets": []}), encoding="utf-8"
    )
    (release_dir / "PythonImporter.SimpleWMS-win.msi").write_bytes(b"msi")
    (release_dir / "PythonImporter.SimpleWMS-1.0.1-full.nupkg").write_bytes(
        b"full"
    )
    (release_dir / "PythonImporter.SimpleWMS-1.0.1-delta.nupkg").write_bytes(
        b"delta"
    )
    parts = release.build_gitee_upload_parts(release_dir, "1.0.1")
    assert [part.name for part in parts] == [
        "PythonImporter.SimpleWMS-win.msi",
        "PythonImporter.SimpleWMS-1.0.1-delta.nupkg",
        "releases.win.json",
    ]
    assert [part.size for part in parts] == [3, 5, len(b'{"Assets": []}')]


def test_build_gitee_upload_parts_splits_large_msi(
    tmp_path: Path, monkeypatch
):
    release = _load_release_module()
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    (release_dir / "releases.win.json").write_bytes(b"{}")
    package = release_dir / "PythonImporter.SimpleWMS-win.msi"
    package.write_bytes(bytes(range(25)))
    monkeypatch.setattr(release, "GITEE_MAX_ATTACH_BYTES", 10)
    parts = release.build_gitee_upload_parts(release_dir, "1.0.1")
    assert [part.name for part in parts] == [
        "PythonImporter.SimpleWMS-win.msi.part001",
        "PythonImporter.SimpleWMS-win.msi.part002",
        "PythonImporter.SimpleWMS-win.msi.part003",
        "releases.win.json",
    ]
    assert [(part.offset, part.size) for part in parts[:3]] == [
        (0, 10),
        (10, 10),
        (20, 5),
    ]


def test_gitee_kept_attachments_filter():
    release = _load_release_module()
    assert release.is_gitee_kept_attachment("releases.win.json", "1.0.1")
    assert release.is_gitee_kept_attachment(
        "PythonImporter.SimpleWMS-win.msi.7z.001", "1.0.1"
    )
    assert release.is_gitee_kept_attachment(
        "PythonImporter.SimpleWMS-1.0.1-delta.nupkg.part001", "1.0.1"
    )
    assert not release.is_gitee_kept_attachment(
        "PythonImporter.SimpleWMS-win-Portable.zip.7z.001", "1.0.1"
    )
    assert not release.is_gitee_kept_attachment(
        "PythonImporter.SimpleWMS-1.0.1-full.nupkg", "1.0.1"
    )
    assert not release.is_gitee_kept_attachment(
        "SimpleWMS-v1.0.1-offline-full.zip.7z.001", "1.0.1"
    )
