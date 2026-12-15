"""utils 目录夹具：日志 sink 隔离与 Qt 事件清理。"""

from __future__ import annotations

import pytest
from loguru import logger


@pytest.fixture(autouse=True)
def clean_loguru_sinks():
    """每个用例前后清空日志 sink，避免测试日志写入真实日志文件。"""
    logger.remove()
    yield
    logger.remove()


@pytest.fixture(autouse=True)
def flush_utils_qt_events(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
