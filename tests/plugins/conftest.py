"""plugins 目录夹具：隔离插件管理器的类级共享状态。"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def reset_plugin_state():
    """每个用例前后清空类级共享字典与图表列表，避免用例互相污染。"""
    from src.common.plugins.plugin_base import ChartSet
    from src.common.plugins.plugin_manager import (
        ChartPluginManager,
        DatabasePluginManager,
    )

    DatabasePluginManager.plugins.clear()
    ChartPluginManager.plugins.clear()
    ChartSet.chart_list.clear()
    yield
    DatabasePluginManager.plugins.clear()
    ChartPluginManager.plugins.clear()
    ChartSet.chart_list.clear()


@pytest.fixture(autouse=True)
def flush_plugin_qt_events(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
