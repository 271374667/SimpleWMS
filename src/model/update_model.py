"""应用更新业务门面：多更新源并行检查、离线更新包与 Velopack 应用更新。"""

from __future__ import annotations

import queue
import re
import shutil
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import loguru
import velopack

from src.core.constant import GITEE_UPDATE_CACHE_DIR, OFFLINE_UPDATE_CACHE_DIR
from src.core.update_metadata import (
    GiteeFeedInfo,
    UpdateCheckResult,
    UpdateMetadata,
    UpdatePackageAsset,
    UpdateSourceSpec,
)
from src.model.offline_update_package import OfflineUpdatePackage
from src.model.update_sources import (
    GITEE_REPO_ENV,
    GITHUB_REPO_URL,
    UPDATE_SOURCE_ENV,
    UpdateSources,
)

__all__ = [
    "GITEE_REPO_ENV",
    "GITHUB_REPO_URL",
    "UPDATE_CHECK_FAILED_MESSAGE",
    "UPDATE_CHECK_TIMEOUT_SEC",
    "UPDATE_SOURCE_ENV",
    "UpdateError",
    "UpdateModel",
]

# 多更新源并行检查时等待首个成功响应的最长时间（秒）
UPDATE_CHECK_TIMEOUT_SEC = 15.0
# 检查更新发生未预期错误时的兜底提示
UPDATE_CHECK_FAILED_MESSAGE = "检查更新失败：发生未知错误，请稍后重试"
_GITHUB_FEED_KIND = "github_feed"

_RELEASE_DATE_PATTERN = re.compile(
    r"^\s*发布日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})\s*$",
    re.MULTILINE,
)
_VERSION_NUMBER_PATTERN = re.compile(r"\d+")


@dataclass(frozen=True)
class _SourceCheckOutcome:
    """单个更新源后台检查的返回结果。"""

    source: UpdateSourceSpec
    result: UpdateCheckResult | None
    error: str | None
    update_info: velopack.UpdateInfo | None = None
    gitee_feed: GiteeFeedInfo | None = None


class UpdateError(RuntimeError):
    """更新流程中可直接展示给用户的错误。"""


class UpdateModel:
    """封装 Velopack UpdateManager 的更新业务门面。

    Note:
        每次操作都新建 ``UpdateManager``，避免 PyO3 对象跨线程共享状态；
        待下载/待应用的 ``UpdateInfo`` 暂存于实例中，由后续步骤使用。
        多源检查时为每个更新源启动独立线程各自创建管理器，最先成功响应的源生效。
    """

    def __init__(
        self,
        *,
        sources: Sequence[UpdateSourceSpec] | None = None,
        offline_cache_dir: Path | None = None,
        gitee_cache_dir: Path | None = None,
        check_timeout_sec: float | None = None,
    ) -> None:
        self._sources_override: tuple[UpdateSourceSpec, ...] | None = (
            tuple(sources) if sources is not None else None
        )
        self._offline_cache_dir: Path = (
            offline_cache_dir or OFFLINE_UPDATE_CACHE_DIR
        )
        self._gitee_cache_dir: Path = gitee_cache_dir or GITEE_UPDATE_CACHE_DIR
        self._check_timeout_sec: float = (
            check_timeout_sec
            if check_timeout_sec is not None
            else UPDATE_CHECK_TIMEOUT_SEC
        )
        self._pending_update_info: velopack.UpdateInfo | None = None
        self._pending_source: UpdateSourceSpec | None = None
        self._pending_gitee_feed: GiteeFeedInfo | None = None
        self._active_offline_dir: Path | None = None

    def check_for_updates(self) -> UpdateCheckResult:
        """并行检查所有候选更新源，首个成功连上的源决定结果。

        Returns:
            当前版本与可选更新元数据。

        Raises:
            UpdateError: 没有可用的更新源，或所有更新源均检查失败；
                错误信息保留各更新源的具体失败原因（超时、HTTP 状态码、缺少资产等）。
        """
        self._reset_pending_state()
        sources = self._resolve_sources()
        if not sources:
            raise UpdateError("检查更新失败：没有可用的更新源")
        try:
            if len(sources) == 1:
                outcome = self._check_single_source(sources[0])
                return self._consume_outcome(outcome)
            return self._check_sources_parallel(sources)
        except UpdateError as exc:
            message = str(exc)
            if message.startswith("检查更新失败："):
                raise
            raise UpdateError(f"检查更新失败：{message}") from exc
        except Exception as exc:
            reason = UpdateModel.describe_exception(exc)
            loguru.logger.error(f"检查更新发生未预期错误：{exc}")
            raise UpdateError(f"检查更新失败：{reason}") from exc

    def prepare_offline_update(
        self, package_path: Path | str
    ) -> UpdateCheckResult:
        """校验并导入离线更新包，准备可供后续下载应用的更新信息。

        Args:
            package_path: 离线更新包文件路径（``.zip`` 或 ``.nupkg``）。

        Returns:
            当前版本与离线更新包的更新元数据。

        Raises:
            UpdateError: 离线包无效、版本无需更新或缺少必要更新文件。
        """
        self._reset_pending_state()
        path = Path(package_path)
        try:
            package_info = OfflineUpdatePackage(
                self._offline_cache_dir
            ).prepare(path)
        except (ValueError, OSError) as exc:
            loguru.logger.error(f"导入离线更新包失败：{exc}")
            raise UpdateError(f"导入离线更新包失败：{exc}") from exc

        source_display = f"离线更新包：{package_info.source_name}"
        try:
            manager = self._create_manager_for_value(
                str(package_info.staging_dir)
            )
            current_version = manager.get_current_version()
            update_info = manager.check_for_updates()
        except UpdateError:
            self._cleanup_directory(package_info.staging_dir)
            raise
        except Exception as exc:
            self._cleanup_directory(package_info.staging_dir)
            loguru.logger.error(f"读取离线更新包失败：{exc}")
            raise UpdateError(f"读取离线更新包失败：{exc}") from exc

        if update_info is None:
            message = self._build_no_offline_update_message(
                current_version, package_info.target_version
            )
            self._cleanup_directory(package_info.staging_dir)
            raise UpdateError(message)

        metadata = self._build_metadata(
            current_version, update_info, source_display
        )
        missing = [
            file_name
            for file_name in metadata.file_names
            if not (package_info.staging_dir / file_name).is_file()
        ]
        if missing:
            if not update_info.DeltasToTarget:
                message = (
                    "离线更新包只包含增量更新文件，但当前安装缺少可用于增量合并的"
                    "基础版本（完整包）。请改用包含完整包的离线更新包。"
                )
            else:
                message = f"离线更新包缺少必要的更新文件：{'、'.join(missing)}"
            self._cleanup_directory(package_info.staging_dir)
            raise UpdateError(message)

        self._pending_update_info = update_info
        self._pending_source = None
        self._pending_gitee_feed = None
        self._active_offline_dir = package_info.staging_dir
        loguru.logger.info(
            f"已导入离线更新包：{package_info.source_name}，"
            f"目标版本 {metadata.latest_version}"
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
        if self._pending_source is not None and (
            self._pending_source.kind == "gitee"
        ):
            self._download_gitee_pending(progress_callback)
            return

        manager = self._create_pending_manager()
        try:
            manager.download_updates(
                self._pending_update_info,
                progress_callback=progress_callback,
            )
        except Exception as exc:
            raise UpdateError(f"下载更新失败：{exc}") from exc
        loguru.logger.success("更新包下载完成")
        self._cleanup_active_staging()

    def apply_pending_update_and_restart(self) -> None:
        """应用已下载的更新并重启应用程序。

        Note:
            该操作会使当前进程退出并由 Velopack 重启到新版本。

        Raises:
            UpdateError: 没有待应用的更新，或启动更新程序失败。
        """
        if self._pending_update_info is None:
            raise UpdateError("没有可应用的更新，请先检查并下载更新")

        manager = self._create_pending_manager()
        try:
            manager.apply_updates_and_restart(self._pending_update_info)
        except Exception as exc:
            raise UpdateError(f"应用更新失败：{exc}") from exc

    def _resolve_sources(self) -> list[UpdateSourceSpec]:
        """返回本次检查使用的更新源列表。"""
        if self._sources_override is not None:
            return list(self._sources_override)
        return UpdateSources.resolve_sources()

    def _check_sources_parallel(
        self, sources: list[UpdateSourceSpec]
    ) -> UpdateCheckResult:
        """并行检查多个更新源，首个成功响应生效。"""
        result_queue: queue.Queue[_SourceCheckOutcome] = queue.Queue()

        def worker(source_spec: UpdateSourceSpec) -> None:
            result_queue.put(self._check_single_source(source_spec))

        for source in sources:
            thread = threading.Thread(
                target=worker,
                args=(source,),
                name=f"update-check-{source.kind}",
                daemon=True,
            )
            thread.start()

        failures: list[str] = []
        remaining_count = len(sources)
        deadline = time.monotonic() + self._check_timeout_sec
        while remaining_count > 0:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                loguru.logger.warning(f"等待 {remaining_count} 个更新源响应超时")
                failures.append(f"等待 {remaining_count} 个更新源响应超时")
                break
            try:
                outcome = result_queue.get(timeout=remaining)
            except queue.Empty:
                loguru.logger.warning(f"等待 {remaining_count} 个更新源响应超时")
                failures.append(f"等待 {remaining_count} 个更新源响应超时")
                break
            remaining_count -= 1
            if outcome.error is None and outcome.result is not None:
                loguru.logger.info(
                    f"更新源 {outcome.source.display_name} 最先响应成功"
                )
                return self._consume_outcome(outcome)
            failures.append(
                f"{outcome.source.display_name}："
                f"{outcome.error or '未返回检查结果'}"
            )
        raise UpdateError(
            "检查更新失败：所有更新源均不可用（" + "；".join(failures) + "）"
        )

    def _check_single_source(
        self, source: UpdateSourceSpec
    ) -> _SourceCheckOutcome:
        """在独立线程中检查单个更新源。"""
        if source.kind == "github":
            return self._check_github_source(source)
        gitee_feed: GiteeFeedInfo | None = None
        try:
            if source.kind == "gitee":
                gitee_feed = UpdateSources.fetch_gitee_feed(
                    source.value, self._gitee_cache_dir
                )
                manager = self._create_manager_for_value(
                    str(gitee_feed.staging_dir)
                )
            else:
                manager = self._create_manager_for_source(source)
            current_version, update_info = self._run_manager_check(manager)
        except Exception as exc:
            error = self._describe_source_error(source, exc)
            loguru.logger.warning(
                f"更新源 {source.display_name} 检查失败：{error}"
            )
            return _SourceCheckOutcome(
                source=source,
                result=None,
                error=error,
            )
        return self._build_source_outcome(
            source, current_version, update_info, gitee_feed
        )

    def _check_github_source(
        self, source: UpdateSourceSpec
    ) -> _SourceCheckOutcome:
        """优先使用 GitHub API 检查，失败后改用 Release 静态 feed 直链。"""
        try:
            manager = self._create_manager_for_source(source)
            current_version, update_info = self._run_manager_check(manager)
        except Exception as exc:
            api_error = self._describe_source_error(source, exc)
            if "不是通过 Velopack 安装" in api_error:
                loguru.logger.warning(
                    f"更新源 {source.display_name} 检查失败：{api_error}"
                )
                return _SourceCheckOutcome(
                    source=source,
                    result=None,
                    error=api_error,
                )
            loguru.logger.warning(
                f"更新源 {source.display_name} GitHub API 检查失败："
                f"{api_error}，改用 feed 直链重试"
            )
            feed_url = UpdateSources.github_feed_base_url(source.value)
            fallback_source = UpdateSourceSpec(
                kind=_GITHUB_FEED_KIND,
                display_name=source.display_name,
                value=feed_url,
            )
            try:
                manager = self._create_manager_for_source(fallback_source)
                current_version, update_info = self._run_manager_check(manager)
            except Exception as fallback_exc:
                feed_error = self._describe_source_error(source, fallback_exc)
                combined = f"GitHub API：{api_error}；feed 直链：{feed_error}"
                loguru.logger.warning(
                    f"更新源 {source.display_name} 检查失败：{combined}"
                )
                return _SourceCheckOutcome(
                    source=source,
                    result=None,
                    error=combined,
                )
            return self._build_source_outcome(
                fallback_source, current_version, update_info, None
            )
        return self._build_source_outcome(
            source, current_version, update_info, None
        )

    @staticmethod
    def _run_manager_check(
        manager: velopack.UpdateManager,
    ) -> tuple[str, velopack.UpdateInfo | None]:
        """执行 Velopack 检查并返回当前版本与更新信息。"""
        current_version = manager.get_current_version()
        update_info = manager.check_for_updates()
        return current_version, update_info

    @staticmethod
    def _describe_source_error(
        source: UpdateSourceSpec, error: Exception
    ) -> str:
        """把单个更新源异常转换为可区分原因的中文说明。"""
        if isinstance(error, UpdateError):
            return str(error)
        if source.kind == "gitee" and isinstance(error, ValueError):
            return str(error)
        return UpdateModel.describe_exception(error)

    @staticmethod
    def describe_exception(error: Exception) -> str:
        """把任意检查/网络上抛异常转换为可区分原因的中文说明。"""
        return UpdateSources.describe_network_error(error)

    def _build_source_outcome(
        self,
        source: UpdateSourceSpec,
        current_version: str,
        update_info: velopack.UpdateInfo | None,
        gitee_feed: GiteeFeedInfo | None,
    ) -> _SourceCheckOutcome:
        """把单个更新源的检查结果转换为后台线程返回值。"""
        if update_info is None:
            return _SourceCheckOutcome(
                source=source,
                result=UpdateCheckResult(
                    current_version=current_version,
                    metadata=None,
                ),
                error=None,
            )
        metadata = self._build_metadata(
            current_version, update_info, source.display_name
        )
        loguru.logger.info(
            f"更新源 {source.display_name} 发现更新："
            f"{metadata.current_version} -> {metadata.latest_version}，"
            f"下载大小 {metadata.download_size} 字节，增量={metadata.is_delta}"
        )
        return _SourceCheckOutcome(
            source=source,
            result=UpdateCheckResult(
                current_version=current_version,
                metadata=metadata,
            ),
            error=None,
            update_info=update_info,
            gitee_feed=gitee_feed,
        )

    def _consume_outcome(self, outcome: _SourceCheckOutcome) -> UpdateCheckResult:
        """把获胜更新源的结果写入待更新状态并返回。"""
        if outcome.error is not None:
            raise UpdateError(outcome.error)
        if outcome.result is None:
            raise UpdateError("检查更新失败：未返回检查结果")
        if outcome.update_info is not None:
            self._pending_update_info = outcome.update_info
            self._pending_source = outcome.source
            self._pending_gitee_feed = outcome.gitee_feed
        return outcome.result

    def _download_gitee_pending(
        self,
        progress_callback: Callable[[int], None] | None,
    ) -> None:
        """先从 Gitee 下载更新包到暂存目录，再交给本地 Velopack 源安装。"""
        info = self._pending_update_info
        feed = self._pending_gitee_feed
        if info is None:
            raise UpdateError("没有可下载的更新，请先检查更新")
        if feed is None:
            raise UpdateError("下载更新失败：缺少 Gitee 更新源缓存")
        selected_assets, _is_delta, _base_version = self._select_update_assets(
            info
        )
        package_assets = [
            UpdatePackageAsset(
                file_name=str(asset.FileName),
                size=int(asset.Size),
                sha1=str(asset.SHA1 or ""),
                sha256=str(asset.SHA256 or ""),
            )
            for asset in selected_assets
        ]

        def on_http_progress(percent: int) -> None:
            if progress_callback is not None:
                progress_callback(int(percent * 90 / 100))

        def on_local_progress(percent: int) -> None:
            if progress_callback is not None:
                clamped = max(0, min(100, int(percent)))
                progress_callback(90 + int(clamped * 10 / 100))

        try:
            UpdateSources.download_gitee_packages(
                feed, package_assets, on_http_progress
            )
            manager = self._create_manager_for_value(str(feed.staging_dir))
            manager.download_updates(info, progress_callback=on_local_progress)
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError(f"下载更新失败：{exc}") from exc
        if progress_callback is not None:
            progress_callback(100)
        loguru.logger.success("更新包下载完成")
        self._cleanup_active_staging()

    def _create_manager_for_source(
        self, source: UpdateSourceSpec
    ) -> velopack.UpdateManager:
        """按更新源描述创建 Velopack UpdateManager。"""
        return self._create_manager_for_value(self._build_source_value(source))

    def _build_source_value(
        self, source: UpdateSourceSpec
    ) -> velopack.GithubSource | velopack.HttpSource | str:
        """把更新源描述转换为 Velopack UpdateManager 接受的 source 参数。"""
        if source.kind == "github":
            return velopack.GithubSource(source.value, None, False)
        if source.kind == _GITHUB_FEED_KIND:
            return velopack.HttpSource(source.value)
        return source.value

    def _create_manager_for_value(
        self, source_value: velopack.GithubSource | velopack.HttpSource | str
    ) -> velopack.UpdateManager:
        """创建 UpdateManager 并包装未安装 Velopack 的错误。"""
        try:
            return velopack.UpdateManager(source_value)
        except Exception as exc:
            raise UpdateError(
                f"当前程序不是通过 Velopack 安装的，无法使用自动更新：{exc}"
            ) from exc

    def _create_pending_manager(self) -> velopack.UpdateManager:
        """为待下载/待应用的更新创建管理器。"""
        if self._active_offline_dir is not None:
            return self._create_manager_for_value(str(self._active_offline_dir))
        if self._pending_gitee_feed is not None:
            return self._create_manager_for_value(
                str(self._pending_gitee_feed.staging_dir)
            )
        if self._pending_source is not None:
            return self._create_manager_for_source(self._pending_source)
        raise UpdateError("没有可应用的更新，请先检查并下载更新")

    def _build_metadata(
        self,
        current_version: str,
        update_info: velopack.UpdateInfo,
        source_display: str,
    ) -> UpdateMetadata:
        """把 Velopack 的 UpdateInfo 转换为界面展示元数据。"""
        target = update_info.TargetFullRelease
        chosen_assets, is_delta, base_version = self._select_update_assets(
            update_info
        )
        if is_delta:
            delta_size: int | None = sum(
                int(asset.Size) for asset in chosen_assets
            )
            download_size = delta_size
        else:
            delta_size = None
            download_size = int(target.Size)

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
            source=source_display,
        )

    @staticmethod
    def _select_update_assets(
        update_info: velopack.UpdateInfo,
    ) -> tuple[list[velopack.VelopackAsset], bool, str | None]:
        """选择本次实际使用的更新包资产（增量优先，降级强制完整包）。"""
        target = update_info.TargetFullRelease
        deltas = list(update_info.DeltasToTarget)
        base_release = update_info.BaseRelease
        is_delta = bool(deltas) and not bool(update_info.IsDowngrade)
        if is_delta:
            base_version = (
                str(base_release.Version) if base_release is not None else None
            )
            return deltas, True, base_version
        return [target], False, None

    @staticmethod
    def _build_no_offline_update_message(
        current_version: str, target_version: str
    ) -> str:
        """生成离线包未命中更新时的提示信息。"""
        target_key = UpdateModel._version_key(target_version)
        current_key = UpdateModel._version_key(current_version)
        if (
            target_key is not None
            and current_key is not None
            and target_key <= current_key
        ):
            return (
                f"离线更新包版本（v{target_version}）不高于当前版本"
                f"（v{current_version}），无需更新。"
            )
        return (
            "离线更新包中没有适用于当前程序的更新，请确认离线更新包属于 "
            "SimpleWMS 且与当前版本通道一致。"
        )

    @staticmethod
    def _version_key(version: str) -> tuple[int, int, int, int] | None:
        """把版本号解析为四位整数元组，无法解析时返回 None。"""
        numbers = [
            int(part) for part in _VERSION_NUMBER_PATTERN.findall(version)[:4]
        ]
        if not numbers:
            return None
        padded = numbers + [0] * (4 - len(numbers))
        return (padded[0], padded[1], padded[2], padded[3])

    @staticmethod
    def _parse_release_notes(notes: str) -> tuple[str, str]:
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

    def _reset_pending_state(self) -> None:
        """清理上一次检查或离线导入留下的待更新状态。"""
        self._pending_update_info = None
        self._pending_source = None
        self._pending_gitee_feed = None
        self._active_offline_dir = None

    def _cleanup_active_staging(self) -> None:
        """下载完成后清理离线/Gitee 暂存目录中的大文件。"""
        directory: Path | None = self._active_offline_dir
        if directory is None and self._pending_gitee_feed is not None:
            directory = self._pending_gitee_feed.staging_dir
        if directory is None:
            return
        self._cleanup_directory(directory)

    @staticmethod
    def _cleanup_directory(directory: Path) -> None:
        """清空暂存目录内容但保留目录本身。"""
        if not directory.exists():
            return
        for child in directory.iterdir():
            try:
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
            except OSError as exc:
                loguru.logger.warning(f"清理更新暂存文件失败：{child}：{exc}")
