"""发布脚本离线包生成测试。"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_release_module() -> types.ModuleType:
    """从 scripts/release.py 加载发布脚本模块。"""
    module_name = "simplewms_release_script"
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


def _feed_asset(
    version: str,
    asset_type: str,
    file_name: str,
    size: int,
) -> dict[str, object]:
    """构造测试用 feed 资产条目。"""
    return {
        "PackageId": "PythonImporter.SimpleWMS",
        "Version": version,
        "Type": asset_type,
        "FileName": file_name,
        "SHA1": "SHA1",
        "SHA256": "SHA256",
        "Size": size,
        "NotesMarkdown": "发布日期：2026-12-21\n\n- 测试",
        "NotesHTML": "",
    }


def test_build_offline_packages_creates_full_and_delta_zips(
    tmp_path: Path,
):
    release = _load_release_module()
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    full_name = "PythonImporter.SimpleWMS-1.0.1-full.nupkg"
    delta_name = "PythonImporter.SimpleWMS-1.0.1-delta.nupkg"
    old_name = "PythonImporter.SimpleWMS-1.10.13-full.nupkg"
    (release_dir / full_name).write_bytes(b"full-package")
    (release_dir / delta_name).write_bytes(b"delta-package")
    (release_dir / old_name).write_bytes(b"old-package")
    feed = {
        "Assets": [
            _feed_asset("1.0.1", "Full", full_name, 12),
            _feed_asset("1.0.1", "Delta", delta_name, 13),
            _feed_asset("1.10.13", "Full", old_name, 11),
        ]
    }
    (release_dir / "releases.win.json").write_text(
        json.dumps(feed), encoding="utf-8"
    )

    outputs = release.build_offline_packages(release_dir, "1.0.1")
    assert [path.name for path in outputs] == [
        "SimpleWMS-v1.0.1-offline-full.zip",
        "SimpleWMS-v1.0.1-offline-delta.zip",
    ]

    with zipfile.ZipFile(outputs[0]) as archive:
        assert sorted(archive.namelist()) == sorted(
            ["releases.win.json", full_name, delta_name]
        )
        embedded = json.loads(archive.read("releases.win.json"))
        assert [
            (asset["Version"], asset["Type"]) for asset in embedded["Assets"]
        ] == [("1.0.1", "Full"), ("1.0.1", "Delta")]

    with zipfile.ZipFile(outputs[1]) as archive:
        assert sorted(archive.namelist()) == sorted(
            ["releases.win.json", delta_name]
        )
        embedded = json.loads(archive.read("releases.win.json"))
        assert [asset["Type"] for asset in embedded["Assets"]] == [
            "Full",
            "Delta",
        ]


def test_has_previous_release_package_checks_other_versions(
    tmp_path: Path,
):
    release = _load_release_module()
    release_dir = tmp_path / "release"
    assert release.has_previous_release_package(release_dir, "1.0.1") is False
    release_dir.mkdir()
    current_full = release_dir / "PythonImporter.SimpleWMS-1.0.1-full.nupkg"
    current_full.write_bytes(b"current")
    assert release.has_previous_release_package(release_dir, "1.0.1") is False
    previous_full = release_dir / "PythonImporter.SimpleWMS-1.10.13-full.nupkg"
    previous_full.write_bytes(b"previous")
    assert release.has_previous_release_package(release_dir, "1.0.1") is True


def test_build_offline_packages_without_delta_only_creates_full(
    tmp_path: Path,
):
    release = _load_release_module()
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    full_name = "PythonImporter.SimpleWMS-1.0.1-full.nupkg"
    (release_dir / full_name).write_bytes(b"full-package")
    feed = {
        "Assets": [_feed_asset("1.0.1", "Full", full_name, 12)]
    }
    (release_dir / "releases.win.json").write_text(
        json.dumps(feed), encoding="utf-8"
    )

    outputs = release.build_offline_packages(release_dir, "1.0.1")
    assert [path.name for path in outputs] == [
        "SimpleWMS-v1.0.1-offline-full.zip"
    ]
    with zipfile.ZipFile(outputs[0]) as archive:
        assert sorted(archive.namelist()) == sorted(
            ["releases.win.json", full_name]
        )
