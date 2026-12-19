"""更新检查与展示使用的数据对象。"""

from __future__ import annotations

from dataclasses import dataclass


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
