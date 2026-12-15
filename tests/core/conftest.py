"""core 目录夹具：转换、序列号、时间筛选与数据类的纯逻辑测试公共数据。"""

from __future__ import annotations

import pytest


@pytest.fixture
def sample_ean13() -> str:
    """返回 id=1 对应的标准 EAN13。"""
    return "0000000000017"


@pytest.fixture
def fixed_times():
    """返回以今天为基准的若干时间点（0/5/10/20/40 天前的中午）。"""

    from datetime import date, datetime, time, timedelta

    today = date.today()

    def _at(days_ago: int) -> datetime:
        day = today - timedelta(days=days_ago)
        return datetime.combine(day, time(12, 0, 0))

    return today, _at
