"""导出文件所在文件夹的打开辅助。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import loguru


class ExportFolderOpener:
    """按业务需要打开导出文件所在文件夹或在资源管理器中选中导出文件。"""

    @staticmethod
    def open_and_select(export_path: str | Path | None) -> bool:
        """用资源管理器打开导出文件所在目录并选中该文件。

        Args:
            export_path: 导出文件路径；为空时不做任何操作。

        Returns:
            成功发起资源管理器打开请求时为 ``True``。
        """
        if not export_path:
            return False
        path = Path(export_path)
        try:
            subprocess.Popen(["explorer.exe", "/select,", str(path)])
        except OSError as error:
            loguru.logger.warning(f"打开导出文件所在目录失败：{path}，原因：{error}")
            return False
        return True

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
