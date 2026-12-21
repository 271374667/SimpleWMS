"""导出文件所在文件夹的可选打开辅助。"""

from __future__ import annotations

import os
from pathlib import Path

import loguru


class ExportFolderOpener:
    """按配置决定是否在导出成功后打开输出文件夹。"""

    @staticmethod
    def open_if_enabled(export_path: str | Path | None, enabled: bool) -> bool:
        """在启用配置时用资源管理器打开导出文件所在目录。

        Args:
            export_path: 导出文件路径；为空时不做任何操作。
            enabled: 是否允许自动打开目录。

        Returns:
            实际调用了目录打开动作时为 ``True``。
        """
        if not enabled or export_path is None:
            return False
        directory = Path(export_path).parent
        try:
            os.startfile(directory)
        except OSError as error:
            loguru.logger.warning(f"打开导出目录失败：{directory}，原因：{error}")
            return False
        return True
