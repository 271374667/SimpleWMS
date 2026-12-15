"""component 目录夹具：Qt 组件测试公共定义。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pytest


@dataclass
class MixedData:
    """涵盖 MVC 表格显示与排序各分支的数据类。"""

    text: str
    number: int
    day: date
    moment: datetime
    ratio: float


@pytest.fixture
def mixed_rows():
    return [
        MixedData("bbb", 2, date(2024, 1, 2), datetime(2024, 1, 2, 1, 2, 3), 1.5),
        MixedData("a", 1, date(2024, 1, 1), datetime(2024, 1, 1, 1, 2, 3), 0.5),
        MixedData("aa", 3, date(2024, 1, 3), datetime(2024, 1, 3, 1, 2, 3), 2.5),
    ]


@pytest.fixture(autouse=True)
def flush_qt_deferred_deletes(qapp):
    """测试结束后立即处理 Qt 延迟删除事件，避免后续用例事件循环访问悬空对象。"""
    from PySide6.QtCore import QCoreApplication, QEvent

    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
