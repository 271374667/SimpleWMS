"""应用更新业务门面：基于 Velopack 实现检查、下载与应用更新。"""

from __future__ import annotations

import os
import re
from collections.abc import Callable

import loguru
import velopack

from src.core.update_metadata import UpdateCheckResult, UpdateMetadata

# GitHub 发布仓库地址（Velopack 通过 GitHub Releases 的 releases.{channel}.json 获取版本信息）
GITHUB_REPO_URL = "https://github.com/271374667/SimpleWMS"

# 本地模拟测试时通过该环境变量覆盖更新源，值为本地目录路径或自定义 URL
UPDATE_SOURCE_ENV = "SIMPLEWMS_UPDATE_SOURCE"

_RELEASE_DATE_PATTERN = re.compile(
    r"^\s*发布日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})\s*$",
    re.MULTILINE,
)


class UpdateError(RuntimeError):
    """更新流程中可直接展示给用户的错误。"""


class UpdateModel:
    """封装 Velopack UpdateManager 的更新业务门面。

    Note:
        每次操作都新建 ``UpdateManager``，避免 PyO3 对象跨线程共享状态；
        待下载/待应用的 ``UpdateInfo`` 暂存于实例中，由后续步骤使用。
    """

    def __init__(self) -> None:
        self._pending_update_info: velopack.UpdateInfo | None = None
        self._source_display: str = ""

    def check_for_updates(self) -> UpdateCheckResult:
        """检查是否有可用更新。

        Returns:
            当前版本与可选更新元数据。

        Raises:
            UpdateError: 当前程序未通过 Velopack 安装，或检查更新失败。
        """
        manager = self._create_manager()
        current_version = manager.get_current_version()
        try:
            update_info = manager.check_for_updates()
        except Exception as exc:
            raise UpdateError(f"检查更新失败：{exc}") from exc

        if update_info is None:
            self._pending_update_info = None
            return UpdateCheckResult(
                current_version=current_version,
                metadata=None,
            )

        self._pending_update_info = update_info
        metadata = self._build_metadata(current_version, update_info)
        loguru.logger.info(
            f"发现可用更新：{metadata.current_version} -> {metadata.latest_version}，"
            f"下载大小 {metadata.download_size} 字节，增量更新={metadata.is_delta}"
        )
        return UpdateCheckResult(
            current_version=current_version,
            metadata=metadata,
        )

    def download_pending_update(
        self,
        progress_callback: Callable[[int], None] | None = None,
    ) -> None:
        """下载已检查到的待更新包（有增量包时自动走增量）。

        Args:
            progress_callback: 下载进度回调，参数为 0-100 的整数。

        Raises:
            UpdateError: 没有待下载的更新，或下载失败。
        """
        if self._pending_update_info is None:
            raise UpdateError("没有可下载的更新，请先检查更新")

        manager = self._create_manager()
        try:
            manager.download_updates(
                self._pending_update_info,
                progress_callback=progress_callback,
            )
        except Exception as exc:
            raise UpdateError(f"下载更新失败：{exc}") from exc
        loguru.logger.success("更新包下载完成")

    def apply_pending_update_and_restart(self) -> None:
        """应用已下载的更新并重启应用程序。

        Note:
            该操作会使当前进程退出并由 Velopack 重启到新版本。

        Raises:
            UpdateError: 没有待应用的更新，或启动更新程序失败。
        """
        if self._pending_update_info is None:
            raise UpdateError("没有可应用的更新，请先检查并下载更新")

        manager = self._create_manager()
        try:
            manager.apply_updates_and_restart(self._pending_update_info)
        except Exception as exc:
            raise UpdateError(f"应用更新失败：{exc}") from exc

    def _create_manager(self) -> velopack.UpdateManager:
        """按配置创建 UpdateManager，并记录更新源展示文本。"""
        source, display = self._resolve_source()
        self._source_display = display
        try:
            return velopack.UpdateManager(source)
        except Exception as exc:
            raise UpdateError(
                f"当前程序不是通过 Velopack 安装的，无法使用自动更新：{exc}"
            ) from exc

    def _resolve_source(self) -> tuple[velopack.GithubSource | str, str]:
        """解析更新源：环境变量覆盖优先，否则使用 GitHub 仓库。"""
        override = os.environ.get(UPDATE_SOURCE_ENV, "").strip()
        if override:
            if override.lower().startswith(("http://", "https://")):
                return override, f"自定义更新源：{override}"
            return override, f"本地更新源：{override}"
        return (
            velopack.GithubSource(GITHUB_REPO_URL, None, False),
            f"GitHub：{GITHUB_REPO_URL}",
        )

    def _build_metadata(
        self,
        current_version: str,
        update_info: velopack.UpdateInfo,
    ) -> UpdateMetadata:
        """把 Velopack 的 UpdateInfo 转换为界面展示元数据。"""
        target = update_info.TargetFullRelease
        deltas = list(update_info.DeltasToTarget)
        base_release = update_info.BaseRelease
        is_delta = bool(deltas) and not bool(update_info.IsDowngrade)

        if is_delta:
            delta_size: int | None = sum(int(asset.Size) for asset in deltas)
            download_size = delta_size
            chosen_assets = deltas
            base_version: str | None = (
                str(base_release.Version) if base_release is not None else None
            )
        else:
            delta_size = None
            download_size = int(target.Size)
            chosen_assets = [target]
            base_version = None

        file_names = tuple(str(asset.FileName) for asset in chosen_assets)
        first_asset = chosen_assets[0]
        checksum = str(first_asset.SHA256 or first_asset.SHA1)
        release_date, notes_markdown = self._parse_release_notes(
            str(target.NotesMarkdown)
        )

        return UpdateMetadata(
            current_version=current_version,
            latest_version=str(target.Version),
            release_date=release_date,
            notes_markdown=notes_markdown,
            is_delta=is_delta,
            download_size=download_size,
            delta_size=delta_size,
            full_size=int(target.Size),
            base_version=base_version,
            package_id=str(target.PackageId),
            file_names=file_names,
            sha256=checksum,
            source=self._source_display,
        )

    def _parse_release_notes(self, notes: str) -> tuple[str, str]:
        """从更新说明中解析发布日期并从正文中移除该行。

        Args:
            notes: Velopack 资产携带的 Markdown 更新说明。

        Returns:
            ``(发布日期, 清理后的更新说明)``；缺少日期行时日期为 ``"未知"``。
        """
        match = _RELEASE_DATE_PATTERN.search(notes)
        release_date = match.group(1) if match is not None else "未知"
        cleaned = _RELEASE_DATE_PATTERN.sub("", notes).strip()
        return release_date, cleaned
