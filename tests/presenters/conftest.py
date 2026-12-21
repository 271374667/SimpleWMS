"""presenters 目录夹具：插件状态隔离与消息记录器。"""

from __future__ import annotations

import pytest

from tests.presenters.helpers import MessageRecorder


@pytest.fixture(autouse=True)
def reset_presenter_plugin_state():
    """每个用例前后重置插件类级状态，避免跨用例累积。"""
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


@pytest.fixture
def recorder() -> MessageRecorder:
    return MessageRecorder()


@pytest.fixture(autouse=True)
def flush_presenter_qt_events(qapp):
    """清理 presenter 视图产生的 Qt 延迟删除事件，避免后续用例访问悬空对象。"""
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
