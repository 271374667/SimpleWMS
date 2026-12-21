"""更新检查与展示使用的数据对象。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UpdateMetadata:
    """一次可用更新的展示元数据。

    Attributes:
        current_version: 当前已安装版本。
        latest_version: 远端最新版本。
        release_date: 发布日期文本，无法解析时为 ``"未知"``。
        notes_markdown: 去除发布日期行后的更新说明（Markdown）。
        is_delta: 是否可通过增量包更新。
        download_size: 本次实际需要下载的字节数（增量包合计或完整包大小）。
        delta_size: 增量包合计字节数；无可用增量时为 ``None``。
        full_size: 完整更新包字节数。
        base_version: 增量更新基于的已安装版本；非增量为 ``None``。
        package_id: Velopack 包 ID。
        file_names: 本次下载涉及的更新包文件名。
        sha256: 本次更新包校验值（增量取首个增量包，完整取完整包）。
        source: 更新源展示文本。
    """

    current_version: str
    latest_version: str
    release_date: str
    notes_markdown: str
    is_delta: bool
    download_size: int
    delta_size: int | None
    full_size: int
    base_version: str | None
    package_id: str
    file_names: tuple[str, ...]
    sha256: str
    source: str

    @staticmethod
    def format_size(size_bytes: int) -> str:
        """将字节数格式化为便于阅读的大小文本。

        Args:
            size_bytes: 字节数。

        Returns:
            带单位的可读大小，例如 ``12.34 MB``。
        """
        if size_bytes < 1024:
            return f"{size_bytes} B"
        if size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        return f"{size_bytes / (1024 * 1024):.2f} MB"


@dataclass(frozen=True)
class UpdateCheckResult:
    """一次检查更新的结果。

    Attributes:
        current_version: 当前已安装版本。
        metadata: 有可用更新时的元数据；已是最新版本时为 ``None``。
    """

    current_version: str
    metadata: UpdateMetadata | None


@dataclass(frozen=True)
class UpdateSourceSpec:
    """一个候选更新源的描述。

    Attributes:
        kind: 更新源类型，可取 ``github``、``gitee``、``http``、``local``。
        display_name: 面向用户展示的更新源名称。
        value: 更新源地址、本地目录路径或 Gitee 仓库地址。
    """

    kind: str
    display_name: str
    value: str


@dataclass(frozen=True)
class OfflinePackageInfo:
    """离线更新包解包后的暂存目录信息。

    Attributes:
        staging_dir: 已解包并生成本地 feed 的暂存目录。
        package_id: 离线更新包的包 ID。
        target_version: 离线更新包内的目标版本。
        source_name: 用户导入的离线更新包文件名。
    """

    staging_dir: Path
    package_id: str
    target_version: str
    source_name: str


@dataclass(frozen=True)
class GiteeFeedInfo:
    """Gitee 更新源下载到本地的 feed 与资产地址信息。

    Attributes:
        staging_dir: 暂存本地 feed 与待下载更新包的目录。
        feed_path: 已写入暂存目录的 feed 文件路径。
        asset_urls: 文件名到 Gitee 下载地址的映射。
    """

    staging_dir: Path
    feed_path: Path
    asset_urls: dict[str, str]


@dataclass(frozen=True)
class UpdatePackageAsset:
    """从更新源下载单个更新包文件所需的元数据。

    Attributes:
        file_name: 保存到离线/镜像暂存目录的文件名。
        size: 期望字节数，未知时为 0。
        sha1: 期望 SHA1 校验值，未知时为空字符串。
        sha256: 期望 SHA256 校验值，未知时为空字符串。
    """

    file_name: str
    size: int = 0
    sha1: str = ""
    sha256: str = ""
