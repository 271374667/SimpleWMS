"""plugins 目录夹具：隔离插件类级页码状态。"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def reset_plugin_state():
    """每个用例前后重置插件类级页码状态。"""
    from src.common.plugins.database_plugins.basic_search_plugin import (
        BasicSearchPlugin,
    )
    from src.common.plugins.database_plugins.inventory_summary_plugin import (
        InventorySummaryPlugin,
    )
    from src.common.plugins.database_plugins.out_of_stock_plugin import OutOfStockPlugin
    from src.common.plugins.database_plugins.return_times_plugin import (
        ReturnTimesPlugin,
    )
    from src.common.plugins.database_plugins.unsalable_plugin import UnsalablePlugin
    from src.common.plugins.plugin_base import DatabasePluginBase

    def _reset():
        for cls in (
            BasicSearchPlugin,
            InventorySummaryPlugin,
            OutOfStockPlugin,
            ReturnTimesPlugin,
            UnsalablePlugin,
            DatabasePluginBase,
        ):
            cls.current_page = 1

    _reset()
    yield
    _reset()


@pytest.fixture(autouse=True)
def flush_plugin_qt_events(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
