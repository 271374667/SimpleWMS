"""应用程序重启工具。"""

from __future__ import annotations

import sys
from pathlib import Path

import loguru
from PySide6.QtCore import QProcess

from src.utils.single_instance import SingleInstance


class AppRestarter:
    """以当前启动参数重新启动应用。"""

    @staticmethod
    def restart() -> bool:
        """释放单实例锁并启动新的应用进程。

        Returns:
            新进程成功启动返回 True，否则返回 False。
        """
        SingleInstance.release()
        executable = sys.executable
        if getattr(sys, "frozen", False):
            arguments = sys.argv[1:]
        else:
            arguments = [str(Path(sys.argv[0]).resolve()), *sys.argv[1:]]
        started, _pid = QProcess.startDetached(executable, arguments)
        if started:
            loguru.logger.info("已启动新的 SimpleWMS 进程，准备退出当前进程")
        else:
            loguru.logger.error("启动新的 SimpleWMS 进程失败")
        return bool(started)
