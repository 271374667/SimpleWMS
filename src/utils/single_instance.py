"""基于 QLockFile 的单实例保护。"""

from __future__ import annotations

import time
from pathlib import Path

import loguru
from PySide6.QtCore import QLockFile

from src.core import constant


class SingleInstance:
    """保证同一数据目录下只运行一个 SimpleWMS 进程。

    锁文件存放在可写数据根目录下，进程异常退出后由 QLockFile 的过期时间自动清理。
    """

    _lock: QLockFile | None = None
    _lock_path: Path | None = None

    @classmethod
    def acquire(cls, lock_path: Path | None = None, timeout_ms: int = 1500) -> bool:
        """尝试获取单实例锁。

        在超时时间内循环尝试，以便应用重启时等待旧进程释放锁。

        Args:
            lock_path: 锁文件路径；默认使用 ``数据根目录/SimpleWMS.lock``。
            timeout_ms: 获取锁的最长等待时间（毫秒）。

        Returns:
            获取成功返回 True，已有实例运行时返回 False。
        """
        if cls._lock is not None and cls._lock.isLocked():
            return False

        path = lock_path or (constant.DATA_ROOT / "SimpleWMS.lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(path))
        lock.setStaleLockTime(10000)

        deadline = time.monotonic() + max(0, timeout_ms) / 1000
        while True:
            if lock.tryLock(100):
                cls._lock = lock
                cls._lock_path = path
                loguru.logger.debug(f"已获取单实例锁：{path}")
                return True
            if time.monotonic() >= deadline:
                break

        loguru.logger.warning(f"检测到另一个 SimpleWMS 实例正在运行：{path}")
        return False

    @classmethod
    def release(cls) -> None:
        """释放当前进程持有的单实例锁。"""
        if cls._lock is not None:
            if cls._lock.isLocked():
                cls._lock.unlock()
            cls._lock = None
            cls._lock_path = None

    @classmethod
    def is_locked(cls) -> bool:
        """当前进程是否持有单实例锁。"""
        return cls._lock is not None and cls._lock.isLocked()
