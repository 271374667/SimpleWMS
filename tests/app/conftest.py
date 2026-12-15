"""app 目录夹具：端到端用例的 Qt 事件清理。"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def flush_app_qt_events(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
