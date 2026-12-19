"""单实例保护与重启工具测试。"""

from __future__ import annotations

from pathlib import Path

from src.utils import app_restarter
from src.utils.app_restarter import AppRestarter
from src.utils.single_instance import SingleInstance


class TestSingleInstance:
    def test_acquire_release_and_reacquire(self, tmp_path: Path):
        lock_path = tmp_path / "SimpleWMS.lock"
        try:
            assert SingleInstance.acquire(lock_path, timeout_ms=100) is True
            assert SingleInstance.is_locked() is True
            # 同一进程再次申请视为重复启动
            assert SingleInstance.acquire(lock_path, timeout_ms=50) is False
            SingleInstance.release()
            assert SingleInstance.is_locked() is False
            assert SingleInstance.acquire(lock_path, timeout_ms=100) is True
        finally:
            SingleInstance.release()


class TestAppRestarter:
    def test_restart_releases_lock_and_starts_detached(self, monkeypatch, tmp_path):
        calls = []

        def fake_start_detached(program, arguments):
            calls.append((program, list(arguments)))
            return (True, 1234)

        monkeypatch.setattr(
            app_restarter.QProcess,
            "startDetached",
            staticmethod(fake_start_detached),
        )
        released = []
        monkeypatch.setattr(
            SingleInstance,
            "release",
            classmethod(lambda cls: released.append(True)),
        )
        assert AppRestarter.restart() is True
        assert released == [True]
        assert len(calls) == 1
        assert calls[0][1]

    def test_restart_failure_returns_false(self, monkeypatch):
        monkeypatch.setattr(
            app_restarter.QProcess,
            "startDetached",
            staticmethod(lambda program, arguments: (False, 0)),
        )
        monkeypatch.setattr(SingleInstance, "release", classmethod(lambda cls: None))
        assert AppRestarter.restart() is False
