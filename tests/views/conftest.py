"""views 目录夹具：Qt 延迟事件清理。"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def flush_qt_events(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
