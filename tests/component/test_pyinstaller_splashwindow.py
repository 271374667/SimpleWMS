"""PyInstaller 启动图封装测试。"""

from __future__ import annotations

import sys
import types

from src.component.pyinstaller_splashwindow import SplashWindow


class TestPyInstallerSplashWindow:
    def test_without_pyi_splash_module_is_noop(self, monkeypatch):
        monkeypatch.delitem(sys.modules, "pyi_splash", raising=False)
        SplashWindow.update_text("hello")
        SplashWindow.close_splash()

    def test_with_pyi_splash_module_delegates(self, monkeypatch):
        fake = types.ModuleType("pyi_splash")
        calls = []
        fake.update_text = lambda text: calls.append(("update", text))
        fake.close = lambda: calls.append(("close", None))
        monkeypatch.setitem(sys.modules, "pyi_splash", fake)
        SplashWindow.update_text("hi")
        SplashWindow.close_splash()
        assert calls == [("update", "hi"), ("close", None)]
