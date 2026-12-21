"""离线更新包解析与本地更新源准备。

支持三种导入形态：
1. 标准离线更新包 ``.zip``：包含 ``releases.win.json`` 与一个或多个 ``.nupkg``；
2. 仅包含一个或多个 ``.nupkg`` 的 ``.zip``（从 ``.nuspec`` 自动生成 feed）；
3. 直接导入单个 ``.nupkg``（完整包或增量包）。
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import stat
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from src.core.update_metadata import OfflinePackageInfo

FEED_FILE_NAME = "releases.win.json"
SUPPORTED_SUFFIXES = (".zip", ".nupkg")
_CHUNK_SIZE = 1024 * 1024
_MANIFEST_PATTERN = re.compile(r"^releases\.[A-Za-z0-9_-]+\.json$")
_PACKAGE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]*$")
_DELTA_MARKERS = (".zsdiff", ".diff", ".shasum")


@dataclass(frozen=True)
class _NuspecInfo:
    """从 nupkg 内 nuspec 提取的元数据。"""

    package_id: str
    version: str
    notes_markdown: str
    notes_html: str
    is_delta: bool


@dataclass(frozen=True)
class _ExtractedPackage:
    """已经从压缩包解出的 nupkg 文件信息。"""

    path: Path
    size: int
    sha1: str
    sha256: str
    nuspec: _NuspecInfo


class OfflineUpdatePackage:
    """解包离线更新包到指定暂存目录并生成 Velopack 可读取的本地 feed。

    Attributes:
        staging_dir: 解包与本地 feed 的目标目录，每次导入前会先清空。
    """

    def __init__(self, staging_dir: Path) -> None:
        self.staging_dir = staging_dir

    def prepare(self, archive_path: Path) -> OfflinePackageInfo:
        """校验离线更新包并解包到暂存目录。

        Args:
            archive_path: 用户选择的 ``.zip`` 或 ``.nupkg`` 文件路径。

        Returns:
            解包后的暂存目录与目标版本信息。

        Raises:
            ValueError: 文件格式、内容结构或校验值不合法。
            OSError: 读取或写入文件失败。
        """
        self._reset_staging()
        try:
            if not archive_path.is_file():
                raise ValueError(f"离线更新包不存在：{archive_path}")
            suffix = archive_path.suffix.lower()
            if suffix not in SUPPORTED_SUFFIXES:
                raise ValueError(
                    f"不支持的离线更新包格式：{archive_path.suffix or '无扩展名'}，"
                    "仅支持 .zip 与 .nupkg"
                )
            if suffix == ".nupkg":
                return self._prepare_single_nupkg(archive_path)
            return self._prepare_zip(archive_path)
        except Exception:
            if self.staging_dir.exists():
                shutil.rmtree(self.staging_dir, ignore_errors=True)
            raise

    def _reset_staging(self) -> None:
        """清空并重建暂存目录。"""
        if self.staging_dir.exists():
            shutil.rmtree(self.staging_dir)
        self.staging_dir.mkdir(parents=True, exist_ok=True)

    def _prepare_single_nupkg(self, archive_path: Path) -> OfflinePackageInfo:
        """处理直接导入的单个 ``.nupkg``。"""
        try:
            with zipfile.ZipFile(archive_path) as archive:
                nuspec = self._read_nuspec(archive)
        except zipfile.BadZipFile as exc:
            raise ValueError("文件不是有效的 nupkg 压缩包") from exc
        canonical_name = self._canonical_name(
            nuspec.package_id, nuspec.version, nuspec.is_delta
        )
        destination = self.staging_dir / canonical_name
        size, sha1, sha256 = self._copy_file_with_hashes(archive_path, destination)
        assets = self._assets_from_packages(
            [
                _ExtractedPackage(
                    path=destination,
                    size=size,
                    sha1=sha1,
                    sha256=sha256,
                    nuspec=nuspec,
                )
            ]
        )
        self._write_feed(assets)
        return OfflinePackageInfo(
            staging_dir=self.staging_dir,
            package_id=nuspec.package_id,
            target_version=nuspec.version,
            source_name=archive_path.name,
        )

    def _prepare_zip(self, archive_path: Path) -> OfflinePackageInfo:
        """处理 ``.zip`` 离线更新包。"""
        try:
            with zipfile.ZipFile(archive_path) as archive:
                entries = self._collect_zip_entries(archive)
                manifests = sorted(
                    name for name in entries if _MANIFEST_PATTERN.fullmatch(name)
                )
                nupkg_names = sorted(
                    name for name in entries if name.lower().endswith(".nupkg")
                )
                if not nupkg_names:
                    raise ValueError("离线更新包中没有 .nupkg 更新包文件")
                if manifests:
                    return self._prepare_zip_with_manifest(
                        archive,
                        entries,
                        manifests,
                        set(nupkg_names),
                        archive_path,
                    )
                return self._prepare_zip_without_manifest(
                    archive,
                    entries,
                    nupkg_names,
                    archive_path,
                )
        except zipfile.BadZipFile as exc:
            raise ValueError("文件不是有效的 zip 压缩包") from exc

    def _collect_zip_entries(
        self, archive: zipfile.ZipFile
    ) -> dict[str, zipfile.ZipInfo]:
        """收集 zip 内文件项，校验路径安全并展开单层顶层目录。"""
        raw_entries: list[tuple[PurePosixPath, zipfile.ZipInfo]] = []
        for info in archive.infolist():
            if info.is_dir():
                continue
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError(f"离线更新包包含不支持的符号链接：{info.filename}")
            normalized = info.filename.replace("\\", "/")
            if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
                raise ValueError(f"离线更新包包含非法绝对路径：{info.filename}")
            pure = PurePosixPath(normalized)
            if any(part == ".." for part in pure.parts):
                raise ValueError(f"离线更新包包含非法路径：{info.filename}")
            if pure.parts and pure.parts[0] == "__MACOSX":
                continue
            if pure.name == ".DS_Store":
                continue
            raw_entries.append((pure, info))

        if not raw_entries:
            raise ValueError("离线更新包为空")
        if any(not pure.parts for pure, _info in raw_entries):
            raise ValueError("离线更新包包含空文件名条目")
        first_parts = {pure.parts[0] for pure, _info in raw_entries}
        should_strip = len(first_parts) == 1 and all(
            len(pure.parts) > 1 for pure, _info in raw_entries
        )
        result: dict[str, zipfile.ZipInfo] = {}
        for pure, info in raw_entries:
            parts = pure.parts[1:] if should_strip else pure.parts
            if len(parts) != 1:
                raise ValueError(
                    f"离线更新包包含不支持的子目录结构：{info.filename}"
                )
            name = parts[0]
            self._ensure_safe_file_name(name)
            if name in result:
                raise ValueError(f"离线更新包包含重名文件：{name}")
            result[name] = info
        return result

    def _prepare_zip_with_manifest(
        self,
        archive: zipfile.ZipFile,
        entries: dict[str, zipfile.ZipInfo],
        manifests: list[str],
        nupkg_names: set[str],
        archive_path: Path,
    ) -> OfflinePackageInfo:
        """使用离线包自带的 feed 清单准备本地更新源。"""
        feed_name = (
            FEED_FILE_NAME if FEED_FILE_NAME in manifests else manifests[0]
        )
        try:
            payload = json.loads(
                archive.read(entries[feed_name]).decode("utf-8-sig")
            )
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"feed 清单不是有效的 JSON：{feed_name}") from exc
        if not isinstance(payload, dict) or not isinstance(
            payload.get("Assets"), list
        ):
            raise ValueError("feed 清单格式无效：缺少 Assets 列表")
        assets: list[dict[str, object]] = []
        for index, item in enumerate(payload["Assets"]):
            asset = self._normalize_feed_asset(item, index)
            if asset is not None:
                assets.append(asset)
        if not assets:
            raise ValueError("feed 清单中没有可用的 Full/Delta 更新包条目")

        delta_versions = {
            str(asset["Version"])
            for asset in assets
            if asset["Type"] == "Delta"
            and str(asset["FileName"]) in nupkg_names
        }
        kept_assets: list[dict[str, object]] = []
        extracted_names: set[str] = set()
        for asset in assets:
            file_name = str(asset["FileName"])
            if file_name in nupkg_names:
                if file_name in extracted_names:
                    kept_assets.append(asset)
                    continue
                destination = self.staging_dir / file_name
                size, sha1, sha256 = self._extract_member_with_hashes(
                    archive, entries[file_name], destination
                )
                self._verify_asset(
                    asset,
                    size=size,
                    sha1=sha1,
                    sha256=sha256,
                    description=file_name,
                )
                kept_assets.append(asset)
                extracted_names.add(file_name)
                continue
            if asset["Type"] == "Full" and str(asset["Version"]) in delta_versions:
                kept_assets.append(asset)
        if not extracted_names:
            raise ValueError("feed 清单未引用离线更新包中的任何 .nupkg 文件")
        self._write_feed(kept_assets)
        target = self._pick_target_asset(kept_assets)
        return OfflinePackageInfo(
            staging_dir=self.staging_dir,
            package_id=str(target["PackageId"]),
            target_version=str(target["Version"]),
            source_name=archive_path.name,
        )

    def _prepare_zip_without_manifest(
        self,
        archive: zipfile.ZipFile,
        entries: dict[str, zipfile.ZipInfo],
        nupkg_names: list[str],
        archive_path: Path,
    ) -> OfflinePackageInfo:
        """无 feed 清单时从 zip 内 nupkg 的 nuspec 生成 feed。"""
        extracted: list[_ExtractedPackage] = []
        for name in nupkg_names:
            temporary = self.staging_dir / f"__extract_{name}"
            size, sha1, sha256 = self._extract_member_with_hashes(
                archive, entries[name], temporary
            )
            try:
                with zipfile.ZipFile(temporary) as package_zip:
                    nuspec = self._read_nuspec(package_zip)
            except zipfile.BadZipFile as exc:
                temporary.unlink(missing_ok=True)
                raise ValueError(f"更新包文件不是有效的 nupkg：{name}") from exc
            canonical_name = self._canonical_name(
                nuspec.package_id, nuspec.version, nuspec.is_delta
            )
            final_path = self.staging_dir / canonical_name
            if final_path.exists():
                temporary.unlink(missing_ok=True)
                raise ValueError(f"离线更新包包含同版本重复包：{name}")
            temporary.replace(final_path)
            extracted.append(
                _ExtractedPackage(
                    path=final_path,
                    size=size,
                    sha1=sha1,
                    sha256=sha256,
                    nuspec=nuspec,
                )
            )
        target_version = max(
            (package.nuspec.version for package in extracted),
            key=self._version_key,
        )
        selected = [
            package
            for package in extracted
            if package.nuspec.version == target_version
        ]
        for package in extracted:
            if package.nuspec.version != target_version:
                package.path.unlink(missing_ok=True)
        assets = self._assets_from_packages(selected)
        self._write_feed(assets)
        target = self._pick_target_asset(assets)
        return OfflinePackageInfo(
            staging_dir=self.staging_dir,
            package_id=str(target["PackageId"]),
            target_version=target_version,
            source_name=archive_path.name,
        )

    def _assets_from_packages(
        self, packages: list[_ExtractedPackage]
    ) -> list[dict[str, object]]:
        """把一组已解包的 nupkg 转换为 feed 资产条目。"""
        assets: list[dict[str, object]] = []
        grouped: dict[str, list[_ExtractedPackage]] = {}
        for package in packages:
            grouped.setdefault(package.nuspec.version, []).append(package)
        if len(grouped) != 1:
            target_version = max(grouped, key=self._version_key)
            packages = grouped[target_version]
        full_package: _ExtractedPackage | None = None
        delta_package: _ExtractedPackage | None = None
        for package in packages:
            if package.nuspec.is_delta:
                if delta_package is not None:
                    raise ValueError("离线更新包包含重复的增量更新包")
                delta_package = package
            else:
                if full_package is not None:
                    raise ValueError("离线更新包包含重复的完整更新包")
                full_package = package
        template = full_package or delta_package
        if template is None:
            raise ValueError("离线更新包中没有可用的更新包")
        if full_package is not None:
            assets.append(self._make_asset(full_package, "Full"))
        elif delta_package is not None:
            nuspec = delta_package.nuspec
            assets.append(
                self._make_asset_dict(
                    package_id=nuspec.package_id,
                    version=nuspec.version,
                    asset_type="Full",
                    file_name=self._canonical_name(
                        nuspec.package_id, nuspec.version, False
                    ),
                    size=0,
                    sha1="",
                    sha256="",
                    notes_markdown=nuspec.notes_markdown,
                    notes_html=nuspec.notes_html,
                )
            )
        if delta_package is not None:
            assets.append(self._make_asset(delta_package, "Delta"))
        return assets

    def _make_asset(
        self, package: _ExtractedPackage, asset_type: str
    ) -> dict[str, object]:
        """根据已解包 nupkg 构建 feed 资产条目。"""
        nuspec = package.nuspec
        canonical_name = self._canonical_name(
            nuspec.package_id,
            nuspec.version,
            asset_type == "Delta",
        )
        if package.path.name != canonical_name:
            new_path = self.staging_dir / canonical_name
            if new_path.exists():
                raise ValueError(f"离线更新包包含重名文件：{canonical_name}")
            package.path.replace(new_path)
        return self._make_asset_dict(
            package_id=nuspec.package_id,
            version=nuspec.version,
            asset_type=asset_type,
            file_name=canonical_name,
            size=package.size,
            sha1=package.sha1,
            sha256=package.sha256,
            notes_markdown=nuspec.notes_markdown,
            notes_html=nuspec.notes_html,
        )

    def _make_asset_dict(
        self,
        *,
        package_id: str,
        version: str,
        asset_type: str,
        file_name: str,
        size: int,
        sha1: str,
        sha256: str,
        notes_markdown: str,
        notes_html: str,
    ) -> dict[str, object]:
        """构建 Velopack feed 资产字典。"""
        return {
            "PackageId": package_id,
            "Version": version,
            "Type": asset_type,
            "FileName": file_name,
            "SHA1": sha1,
            "SHA256": sha256,
            "Size": size,
            "NotesMarkdown": notes_markdown,
            "NotesHTML": notes_html,
        }

    def _normalize_feed_asset(
        self, item: object, index: int
    ) -> dict[str, object] | None:
        """校验并规范化 feed 中的单个资产条目。"""
        if not isinstance(item, dict):
            raise ValueError(f"feed 清单第 {index + 1} 个条目不是对象")
        asset_type = item.get("Type")
        if asset_type not in ("Full", "Delta"):
            return None
        package_id = item.get("PackageId")
        version = item.get("Version")
        file_name = item.get("FileName")
        size = item.get("Size")
        if not isinstance(package_id, str) or not _PACKAGE_ID_PATTERN.fullmatch(
            package_id
        ):
            raise ValueError(f"feed 清单第 {index + 1} 个条目 PackageId 无效")
        if not isinstance(version, str) or not _VERSION_PATTERN.fullmatch(version):
            raise ValueError(f"feed 清单第 {index + 1} 个条目 Version 无效")
        if not isinstance(file_name, str):
            raise ValueError(f"feed 清单第 {index + 1} 个条目缺少 FileName")
        self._ensure_safe_file_name(file_name)
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise ValueError(f"feed 清单第 {index + 1} 个条目 Size 无效")
        sha1 = item.get("SHA1", "")
        sha256 = item.get("SHA256", "")
        notes_markdown = item.get("NotesMarkdown", "")
        notes_html = item.get("NotesHTML", "")
        if not isinstance(sha1, str) or not isinstance(sha256, str):
            raise ValueError(f"feed 清单第 {index + 1} 个条目校验值格式无效")
        if not isinstance(notes_markdown, str) or not isinstance(notes_html, str):
            raise ValueError(f"feed 清单第 {index + 1} 个条目更新说明格式无效")
        return self._make_asset_dict(
            package_id=package_id,
            version=version,
            asset_type=str(asset_type),
            file_name=file_name,
            size=size,
            sha1=sha1,
            sha256=sha256,
            notes_markdown=notes_markdown,
            notes_html=notes_html,
        )

    def _verify_asset(
        self,
        asset: dict[str, object],
        *,
        size: int,
        sha1: str,
        sha256: str,
        description: str,
    ) -> None:
        """校验解包文件与 feed 中的大小及哈希一致。"""
        expected_size = int(asset["Size"])
        if expected_size != size:
            raise ValueError(
                f"离线更新包文件大小不匹配：{description}（期望 {expected_size}，实际 {size}）"
            )
        expected_sha1 = str(asset["SHA1"]).strip().lower()
        if expected_sha1 and expected_sha1 != sha1.lower():
            raise ValueError(f"离线更新包文件 SHA1 校验失败：{description}")
        expected_sha256 = str(asset["SHA256"]).strip().lower()
        if expected_sha256 and expected_sha256 != sha256.lower():
            raise ValueError(f"离线更新包文件 SHA256 校验失败：{description}")

    def _read_nuspec(self, archive: zipfile.ZipFile) -> _NuspecInfo:
        """从 nupkg 内读取 nuspec 元数据。"""
        nuspec_names = [
            name for name in archive.namelist() if name.lower().endswith(".nuspec")
        ]
        if len(nuspec_names) != 1:
            raise ValueError("nupkg 缺少唯一的 .nuspec 元数据文件")
        try:
            root = ET.fromstring(archive.read(nuspec_names[0]))
        except ET.ParseError as exc:
            raise ValueError("nupkg 的 .nuspec 元数据不是有效的 XML") from exc
        metadata = next(
            (child for child in root if self._local_tag(child.tag) == "metadata"),
            None,
        )
        if metadata is None:
            raise ValueError("nupkg 的 .nuspec 缺少 metadata 节点")
        fields: dict[str, str] = {}
        for child in metadata:
            fields[self._local_tag(child.tag)] = (child.text or "").strip()
        package_id = fields.get("id", "")
        version = fields.get("version", "")
        if not _PACKAGE_ID_PATTERN.fullmatch(package_id):
            raise ValueError(f"nupkg 的包 ID 无效：{package_id or '空'}")
        if not _VERSION_PATTERN.fullmatch(version):
            raise ValueError(f"nupkg 的版本号无效：{version or '空'}")
        has_delta_marker = any(
            name.replace("\\", "/").startswith("lib/app/")
            and name.lower().endswith(_DELTA_MARKERS)
            for name in archive.namelist()
        )
        is_delta = has_delta_marker or str(
            archive.filename
        ).lower().endswith("-delta.nupkg")
        return _NuspecInfo(
            package_id=package_id,
            version=version,
            notes_markdown=fields.get("releaseNotes", ""),
            notes_html=fields.get("releaseNotesHtml", ""),
            is_delta=is_delta,
        )

    @staticmethod
    def _local_tag(tag: str) -> str:
        """去掉 XML 命名空间后返回本地标签名。"""
        return tag.rsplit("}", 1)[-1]

    def _canonical_name(
        self, package_id: str, version: str, is_delta: bool
    ) -> str:
        """生成 Velopack 约定的更新包文件名。"""
        suffix = "delta" if is_delta else "full"
        return f"{package_id}-{version}-{suffix}.nupkg"

    def _write_feed(self, assets: list[dict[str, object]]) -> None:
        """把资产清单写入暂存目录的 feed 文件。"""
        feed_path = self.staging_dir / FEED_FILE_NAME
        feed_path.write_text(
            json.dumps({"Assets": assets}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _pick_target_asset(
        self, assets: list[dict[str, object]]
    ) -> dict[str, object]:
        """从 feed 条目中选出目标版本的 Full 条目。"""
        full_assets = [asset for asset in assets if asset["Type"] == "Full"]
        candidates = full_assets or assets
        if not candidates:
            raise ValueError("离线更新包中没有可用的更新包条目")
        return max(candidates, key=lambda asset: self._version_key(str(asset["Version"])))

    @staticmethod
    def _version_key(version: str) -> tuple[int, int, int, int]:
        """把版本号转换为可比较的整数元组。"""
        numbers = [int(part) for part in re.findall(r"\d+", version)[:4]]
        padded = numbers + [0] * (4 - len(numbers))
        return (padded[0], padded[1], padded[2], padded[3])

    @staticmethod
    def _ensure_safe_file_name(name: str) -> None:
        """确保文件名是单层安全文件名，阻止路径穿越。"""
        if (
            not name
            or name in (".", "..")
            or "/" in name
            or "\\" in name
            or "\x00" in name
            or Path(name).name != name
        ):
            raise ValueError(f"离线更新包包含非法文件名：{name!r}")

    def _extract_member_with_hashes(
        self,
        archive: zipfile.ZipFile,
        info: zipfile.ZipInfo,
        destination: Path,
    ) -> tuple[int, str, str]:
        """从 zip 解出文件并返回大小与 SHA1/SHA256。"""
        sha1 = hashlib.sha1()
        sha256 = hashlib.sha256()
        size = 0
        with archive.open(info) as source, open(destination, "wb") as target:
            while True:
                chunk = source.read(_CHUNK_SIZE)
                if not chunk:
                    break
                target.write(chunk)
                sha1.update(chunk)
                sha256.update(chunk)
                size += len(chunk)
        return size, sha1.hexdigest().upper(), sha256.hexdigest().upper()

    def _copy_file_with_hashes(
        self, source_path: Path, destination: Path
    ) -> tuple[int, str, str]:
        """复制文件并计算大小与 SHA1/SHA256。"""
        sha1 = hashlib.sha1()
        sha256 = hashlib.sha256()
        size = 0
        with open(source_path, "rb") as source, open(destination, "wb") as target:
            while True:
                chunk = source.read(_CHUNK_SIZE)
                if not chunk:
                    break
                target.write(chunk)
                sha1.update(chunk)
                sha256.update(chunk)
                size += len(chunk)
        return size, sha1.hexdigest().upper(), sha256.hexdigest().upper()
