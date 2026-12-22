"""更新源解析、Gitee 发布源读取与安装包下载。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import BinaryIO, cast

import loguru

from src.core.update_metadata import (
    GiteeFeedInfo,
    UpdatePackageAsset,
    UpdateSourceSpec,
)

GITHUB_REPO_URL = "https://github.com/271374667/SimpleWMS"
DEFAULT_GITEE_REPO_URL = "https://gitee.com/sun-programing/simple-wms"
UPDATE_SOURCE_ENV = "SIMPLEWMS_UPDATE_SOURCE"
GITEE_REPO_ENV = "SIMPLEWMS_GITEE_REPO"
_GITEE_TOKEN_ENVS = (
    "SIMPLEWMS_GITEE_TOKEN",
    "GITEE_TOKEN",
    "GITEE_ACCESS_TOKEN",
)
_DISABLED_VALUES = ("0", "off", "false", "none", "disable", "disabled")

FEED_FILE_NAME = "releases.win.json"
_HTTP_TIMEOUT_SEC = 10.0
_HTTP_DOWNLOAD_TIMEOUT_SEC = 60.0
_MAX_FEED_BYTES = 10 * 1024 * 1024
_CHUNK_SIZE = 1024 * 1024
_HTTP_STATUS_HINTS = {
    400: "请求参数无效",
    401: "身份验证失败",
    403: "访问被拒绝（可能触发接口限流）",
    404: "资源不存在",
    408: "请求超时",
    429: "请求过于频繁",
    500: "服务器内部错误",
    502: "网关错误",
    503: "服务暂不可用",
    504: "网关超时",
}
_HTTP_STATUS_PATTERN = re.compile(
    r"(?:http|status)(?:\s+(?:error|status|code))?\s*[:：]?\s*(\d{3})"
)


class UpdateSources:
    """维护候选更新源列表，并负责 Gitee 源的 feed/更新包下载。"""

    @staticmethod
    def resolve_sources() -> list[UpdateSourceSpec]:
        """解析本次检查要并行的更新源列表。

        ``SIMPLEWMS_UPDATE_SOURCE`` 优先：设置后只使用该本地目录或自定义 URL，
        用于本地模拟与自定义镜像。未设置时默认并行检查 GitHub 与 Gitee；
        Gitee 地址可用 ``SIMPLEWMS_GITEE_REPO`` 覆盖，设为空值可关闭 Gitee 源。

        Returns:
            按检查顺序排列的更新源描述列表。
        """
        override = os.environ.get(UPDATE_SOURCE_ENV, "").strip()
        if override:
            if override.lower().startswith(("http://", "https://")):
                return [
                    UpdateSourceSpec(
                        kind="http",
                        display_name=f"自定义更新源：{override}",
                        value=override,
                    )
                ]
            return [
                UpdateSourceSpec(
                    kind="local",
                    display_name=f"本地更新源：{override}",
                    value=override,
                )
            ]

        sources = [
            UpdateSourceSpec(
                kind="github",
                display_name=f"GitHub：{GITHUB_REPO_URL}",
                value=GITHUB_REPO_URL,
            )
        ]
        gitee_raw = os.environ.get(GITEE_REPO_ENV)
        gitee_value = (
            DEFAULT_GITEE_REPO_URL if gitee_raw is None else gitee_raw.strip()
        )
        if gitee_value and gitee_value.lower() not in _DISABLED_VALUES:
            try:
                canonical = UpdateSources.canonicalize_gitee_repo(gitee_value)
            except ValueError as exc:
                loguru.logger.warning(f"忽略无效的 Gitee 更新源配置：{exc}")
            else:
                sources.append(
                    UpdateSourceSpec(
                        kind="gitee",
                        display_name=f"Gitee：{canonical}",
                        value=canonical,
                    )
                )
        return sources

    @staticmethod
    def canonicalize_gitee_repo(repo_value: str) -> str:
        """把 Gitee 仓库地址规范为 ``https://gitee.com/owner/repo``。

        Args:
            repo_value: 完整地址、``gitee.com/owner/repo`` 或 ``owner/repo``。

        Returns:
            规范化后的仓库地址。

        Raises:
            ValueError: 不是合法的 Gitee 仓库地址。
        """
        value = repo_value.strip()
        if not value:
            raise ValueError("Gitee 仓库地址为空")
        if value.lower().startswith(("http://", "https://")):
            parsed = urllib.parse.urlparse(value)
            path_text = parsed.path
        else:
            path_text = value
        parts = [part for part in path_text.split("/") if part]
        if parts and parts[0].lower() == "gitee.com":
            parts = parts[1:]
        if len(parts) < 2:
            raise ValueError(f"Gitee 仓库地址格式无效：{repo_value}")
        owner = parts[0]
        repo = parts[1]
        if repo.lower().endswith(".git"):
            repo = repo[:-4]
        if not owner or not repo:
            raise ValueError(f"Gitee 仓库地址格式无效：{repo_value}")
        return f"https://gitee.com/{owner}/{repo}"

    @staticmethod
    def parse_gitee_repo(repo_url: str) -> tuple[str, str]:
        """解析规范化仓库地址中的 owner 与 repo。"""
        canonical = UpdateSources.canonicalize_gitee_repo(repo_url)
        parsed = urllib.parse.urlparse(canonical)
        parts = [part for part in parsed.path.split("/") if part]
        return parts[0], parts[1]

    @staticmethod
    def github_feed_base_url(repo_url: str) -> str:
        """构造 GitHub Release 静态 feed 的基础地址。

        Args:
            repo_url: GitHub 仓库地址。

        Returns:
            ``https://github.com/owner/repo/releases/latest/download`` 形式的基础地址，
            供 Velopack ``HttpSource`` 拼接 ``releases.win.json``。
        """
        return f"{repo_url.strip().rstrip('/')}/releases/latest/download"

    @staticmethod
    def fetch_gitee_feed(repo_url: str, staging_dir: Path) -> GiteeFeedInfo:
        """从 Gitee 最新 Release 读取 feed 并下载到暂存目录。

        Args:
            repo_url: Gitee 仓库地址。
            staging_dir: 保存本地 feed 与后续更新包的暂存目录。

        Returns:
            本地 feed 信息与资产下载地址映射。

        Raises:
            ValueError: Gitee 接口返回异常、缺少 feed 资产或网络请求失败。
        """
        owner, repo = UpdateSources.parse_gitee_repo(repo_url)
        token = UpdateSources._gitee_token()
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)
        api_base = f"https://gitee.com/api/v5/repos/{owner}/{repo}"
        latest = UpdateSources._http_get_json(
            f"{api_base}/releases/latest", token
        )
        if not isinstance(latest, dict):
            raise ValueError("Gitee 最新发布接口返回格式无效")
        release_id = latest.get("id")
        asset_urls = UpdateSources._collect_gitee_asset_map(
            latest.get("assets"), api_base, release_id
        )
        has_feed = FEED_FILE_NAME in asset_urls
        has_package = any(
            name.lower().endswith(".nupkg") or ".nupkg.part" in name.lower()
            for name in asset_urls
        )
        if release_id is not None and (not has_feed or not has_package):
            attach_files = UpdateSources._http_get_json(
                f"{api_base}/releases/{release_id}/attach_files", token
            )
            asset_urls.update(
                UpdateSources._collect_gitee_asset_map(
                    attach_files, api_base, release_id
                )
            )
        feed_url = asset_urls.get(FEED_FILE_NAME)
        if feed_url is None:
            raise ValueError("Gitee 最新发布中缺少 releases.win.json 资产")
        feed_bytes = UpdateSources._http_get_bytes(
            feed_url, _MAX_FEED_BYTES, token
        )
        try:
            payload = json.loads(feed_bytes.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Gitee 更新源返回的 releases.win.json 格式无效") from exc
        if not isinstance(payload, dict) or not isinstance(
            payload.get("Assets"), list
        ):
            raise ValueError("Gitee 更新源返回的 releases.win.json 缺少 Assets 列表")
        feed_path = staging_dir / FEED_FILE_NAME
        feed_path.write_bytes(feed_bytes)
        final_urls = {
            name: UpdateSources._with_token(url, token)
            for name, url in asset_urls.items()
        }
        return GiteeFeedInfo(
            staging_dir=staging_dir,
            feed_path=feed_path,
            asset_urls=final_urls,
        )

    @staticmethod
    def download_gitee_packages(
        feed: GiteeFeedInfo,
        assets: Sequence[UpdatePackageAsset],
        progress_callback: Callable[[int], None] | None = None,
    ) -> None:
        """从 Gitee 下载指定更新包到本地暂存目录并校验。

        Args:
            feed: Gitee feed 返回的资产地址映射。
            assets: 需要下载的更新包文件列表。
            progress_callback: 下载进度回调，参数为 0-100 的整数。

        Raises:
            ValueError: 缺少下载地址、网络失败或校验不通过。
        """
        if not assets:
            raise ValueError("没有需要从 Gitee 下载的更新包文件")
        total_size = sum(max(asset.size, 0) for asset in assets)
        downloaded_total = 0
        if progress_callback is not None:
            progress_callback(0)

        def on_chunk(chunk_size: int) -> None:
            nonlocal downloaded_total
            downloaded_total += chunk_size
            if progress_callback is not None and total_size > 0:
                percent = min(99, int(downloaded_total * 100 / total_size))
                progress_callback(percent)

        for asset in assets:
            urls = UpdateSources._resolve_gitee_package_urls(
                feed, asset.file_name
            )
            destination = feed.staging_dir / asset.file_name
            part_path = destination.with_name(destination.name + ".part")
            UpdateSources._download_file(urls, part_path, asset, on_chunk)
            part_path.replace(destination)
        if progress_callback is not None:
            progress_callback(100)

    @staticmethod
    def _gitee_token() -> str | None:
        """从环境变量读取 Gitee 访问令牌。"""
        for name in _GITEE_TOKEN_ENVS:
            value = os.environ.get(name, "").strip()
            if value:
                return value
        return None

    @staticmethod
    def _collect_gitee_asset_map(
        payload: object,
        api_base: str,
        release_id: object,
    ) -> dict[str, str]:
        """从 Gitee 发布或附件接口响应中提取文件名到下载地址映射。"""
        items: list[object]
        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict):
            nested = next(
                (
                    payload.get(key)
                    for key in ("assets", "attach_files", "files")
                    if isinstance(payload.get(key), list)
                ),
                None,
            )
            if isinstance(nested, list):
                items = nested
            elif "name" in payload or "browser_download_url" in payload:
                items = [payload]
            else:
                items = []
        else:
            items = []
        result: dict[str, str] = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("file_name")
            url = (
                item.get("browser_download_url")
                or item.get("download_url")
                or item.get("url")
            )
            if not isinstance(name, str) and isinstance(url, str):
                url_path = urllib.parse.urlparse(url).path
                name = urllib.parse.unquote(
                    url_path.rsplit("/", 1)[-1]
                )
            if not isinstance(name, str) or not name:
                continue
            if "/" in name or "\\" in name or name in (".", ".."):
                continue
            if not isinstance(url, str) or not url:
                attach_id = item.get("id")
                if attach_id is not None and release_id is not None:
                    url = (
                        f"{api_base}/releases/{release_id}/attach_files/"
                        f"{attach_id}/download"
                    )
                else:
                    continue
            if url.startswith("/"):
                url = f"https://gitee.com{url}"
            result[name] = url
        return result

    @staticmethod
    def _with_token(url: str, token: str | None) -> str:
        """在 Gitee 请求地址上附加访问令牌。"""
        if not token:
            return url
        parsed = urllib.parse.urlparse(url)
        query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if any(key == "access_token" for key, _value in query):
            return url
        if "gitee.com" not in parsed.netloc.lower():
            return url
        query.append(("access_token", token))
        return urllib.parse.urlunparse(
            parsed._replace(query=urllib.parse.urlencode(query))
        )

    @staticmethod
    def _open_url(url: str, timeout: float) -> BinaryIO:
        """打开 URL 并返回可流式读取的响应对象。"""
        request = urllib.request.Request(
            url, headers={"User-Agent": "SimpleWMS-Update"}
        )
        return cast(BinaryIO, urllib.request.urlopen(request, timeout=timeout))

    @staticmethod
    def _http_get_json(url: str, token: str | None) -> object:
        """请求 Gitee JSON 接口并解析为 Python 对象。"""
        final_url = UpdateSources._with_token(url, token)
        try:
            with UpdateSources._open_url(final_url, _HTTP_TIMEOUT_SEC) as response:
                raw = response.read(_MAX_FEED_BYTES + 1)
        except Exception as exc:
            raise ValueError(
                f"Gitee 接口请求失败：{UpdateSources.describe_network_error(exc)}"
            ) from exc
        if len(raw) > _MAX_FEED_BYTES:
            raise ValueError("Gitee 接口响应过大")
        try:
            return json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Gitee 接口返回的不是有效 JSON") from exc

    @staticmethod
    def _http_get_bytes(
        url: str, max_bytes: int, token: str | None
    ) -> bytes:
        """下载较小的文本/JSON 资源并限制最大字节数。"""
        final_url = UpdateSources._with_token(url, token)
        try:
            with UpdateSources._open_url(final_url, _HTTP_TIMEOUT_SEC) as response:
                raw = response.read(max_bytes + 1)
        except Exception as exc:
            raise ValueError(
                f"Gitee 资源下载失败：{UpdateSources.describe_network_error(exc)}"
            ) from exc
        if len(raw) > max_bytes:
            raise ValueError("Gitee 资源文件过大")
        return raw

    @staticmethod
    def _resolve_gitee_package_urls(
        feed: GiteeFeedInfo, file_name: str
    ) -> list[str]:
        """解析更新包对应的单个下载地址或按序号排列的分卷地址。

        Gitee 单个附件大小受限，较大的 nupkg 会按 ``<文件名>.part001``、
        ``.part002`` 的顺序拆成多个附件上传；客户端按序号顺序下载并拼接。

        Args:
            feed: Gitee 资产地址映射。
            file_name: feed 中的更新包文件名。

        Returns:
            按下载顺序排列的 URL 列表。

        Raises:
            ValueError: 单个文件与分卷都不存在，或分卷序号不连续。
        """
        direct_url = feed.asset_urls.get(file_name)
        if direct_url is not None:
            return [direct_url]
        prefix = f"{file_name}.part"
        parts: list[tuple[int, str]] = []
        for name, url in feed.asset_urls.items():
            if not name.startswith(prefix):
                continue
            suffix = name[len(prefix) :]
            if suffix.isdigit():
                parts.append((int(suffix), url))
        if not parts:
            raise ValueError(f"Gitee 更新源缺少文件下载地址：{file_name}")
        parts.sort(key=lambda item: item[0])
        indexes = [index for index, _url in parts]
        expected_indexes = list(range(1, len(parts) + 1))
        if indexes != expected_indexes:
            raise ValueError(f"Gitee 更新源分卷不完整：{file_name}")
        return [url for _index, url in parts]

    @staticmethod
    def _download_file(
        urls: Sequence[str],
        destination: Path,
        expected: UpdatePackageAsset,
        on_chunk: Callable[[int], None],
    ) -> None:
        """按顺序流式下载单个更新包（或全部分卷）并校验大小与哈希。"""
        sha1 = hashlib.sha1()
        sha256 = hashlib.sha256()
        size = 0
        try:
            with open(destination, "wb") as target:
                for url in urls:
                    with UpdateSources._open_url(
                        url, _HTTP_DOWNLOAD_TIMEOUT_SEC
                    ) as response:
                        while True:
                            chunk = response.read(_CHUNK_SIZE)
                            if not chunk:
                                break
                            target.write(chunk)
                            sha1.update(chunk)
                            sha256.update(chunk)
                            size += len(chunk)
                            on_chunk(len(chunk))
        except Exception as exc:
            destination.unlink(missing_ok=True)
            raise ValueError(
                f"下载更新包失败（{expected.file_name}）："
                f"{UpdateSources.describe_network_error(exc)}"
            ) from exc
        if expected.size > 0 and size != expected.size:
            destination.unlink(missing_ok=True)
            raise ValueError(
                f"下载文件大小不匹配：{expected.file_name}"
                f"（期望 {expected.size}，实际 {size}）"
            )
        if expected.sha1 and expected.sha1.lower() != sha1.hexdigest().lower():
            destination.unlink(missing_ok=True)
            raise ValueError(f"下载文件 SHA1 校验失败：{expected.file_name}")
        if expected.sha256 and expected.sha256.lower() != sha256.hexdigest().lower():
            destination.unlink(missing_ok=True)
            raise ValueError(f"下载文件 SHA256 校验失败：{expected.file_name}")

    @staticmethod
    def describe_network_error(error: Exception) -> str:
        """把网络异常或错误文本转换成可区分原因的中文说明。

        Args:
            error: 捕获到的异常对象。

        Returns:
            面向用户的中文原因描述，尽量区分 HTTP 状态码、超时、DNS、
            TLS/SSL 与连接被重置等情况。
        """
        if isinstance(error, urllib.error.HTTPError):
            return UpdateSources._format_http_status(error.code)
        if isinstance(error, urllib.error.URLError):
            reason = error.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                return "连接超时"
            if isinstance(reason, ssl.SSLError):
                return "TLS/SSL 握手失败"
            reason_text = str(reason)
            if reason_text.lower() in ("timed out", "timeout"):
                return "连接超时"
            if isinstance(reason, OSError):
                return UpdateSources.describe_network_error(reason)
            return f"无法连接（{reason_text}）"
        if isinstance(error, (TimeoutError, socket.timeout)):
            return "请求超时"
        if isinstance(error, ssl.SSLError):
            return "TLS/SSL 握手失败"
        if isinstance(error, socket.gaierror):
            return "域名解析失败"
        if isinstance(error, ConnectionRefusedError):
            return "连接被拒绝"
        if isinstance(error, ConnectionResetError):
            return "连接被重置"
        if isinstance(error, OSError):
            text = str(error)
            lowered = text.lower()
            if "ssl" in lowered or "asn1" in lowered or "tls" in lowered:
                return "TLS/SSL 握手失败"
            if "timed out" in lowered or "timeout" in lowered:
                return "连接超时"
            if "refused" in lowered:
                return "连接被拒绝"
            if "reset" in lowered or "aborted" in lowered:
                return "连接被重置"
            if "getaddrinfo" in lowered or "name or service" in lowered:
                return "域名解析失败"
            return f"网络错误（{text}）"
        return UpdateSources._describe_error_text(str(error))

    @staticmethod
    def _describe_error_text(text: str) -> str:
        """根据错误文本归类更新源异常原因。"""
        stripped = text.strip()
        lowered = stripped.lower()
        match = _HTTP_STATUS_PATTERN.search(lowered)
        if match is not None:
            return UpdateSources._format_http_status(int(match.group(1)))
        if "rate limit" in lowered or "too many requests" in lowered:
            return "请求被限流（HTTP 429）"
        if "timed out" in lowered or "timeout" in lowered or "超时" in stripped:
            return "连接超时"
        if (
            "dns" in lowered
            or "getaddrinfo" in lowered
            or "name or service" in lowered
            or "nodename" in lowered
        ):
            return "域名解析失败"
        if (
            "ssl" in lowered
            or "tls" in lowered
            or "asn1" in lowered
            or "certificate" in lowered
        ):
            return "TLS/SSL 握手失败"
        if "refused" in lowered:
            return "连接被拒绝"
        if (
            "reset" in lowered
            or "broken pipe" in lowered
            or "connection closed" in lowered
        ):
            return "连接被重置"
        if (
            "not installed" in lowered
            or "notinstalled" in lowered
            or "not properly installed" in lowered
            or "auto-locate app manifest" in lowered
            or "app manifest" in lowered
        ):
            return "当前程序不是通过 Velopack 安装的，无法使用自动更新"
        if (
            "network error" in lowered
            or "error sending request" in lowered
            or "connection" in lowered
            or "connect" in lowered
        ):
            return "无法连接更新服务器"
        return stripped or "未知错误"

    @staticmethod
    def _format_http_status(code: int) -> str:
        """格式化 HTTP 状态码及对应中文提示。"""
        hint = _HTTP_STATUS_HINTS.get(code)
        if hint:
            return f"HTTP {code}（{hint}）"
        return f"HTTP {code}"
