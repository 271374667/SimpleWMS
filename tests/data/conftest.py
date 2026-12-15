"""data 目录夹具：数据库服务、控制器与模型测试公共数据。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest


@pytest.fixture
def recent_and_old_batches(batch_factory, wave_factory):
    """返回一对（近 10 天，40 天前）的批次与波次。"""
    now = datetime.now()
    recent_batch = batch_factory("202601101", created_time=now - timedelta(days=10))
    old_batch = batch_factory("202401102", created_time=now - timedelta(days=40))
    recent_wave = wave_factory("20260110101", created_time=now - timedelta(days=10))
    old_wave = wave_factory("20240101102", created_time=now - timedelta(days=40))
    return recent_batch, old_batch, recent_wave, old_wave
