"""入库统计时间口径读取工具。"""

from __future__ import annotations

from datetime import datetime


class TimeBasis:
    """读取统计时间口径配置并区分批次时间与逐件时间。

    Attributes:
        BATCH: 批次时间口径配置值。
        ITEM: 逐件入库时间口径配置值。
    """

    BATCH: str = "batch"
    ITEM: str = "item"

    @staticmethod
    def current() -> str:
        """返回当前配置的统计时间口径。

        Returns:
            ``batch`` 或 ``item``；读取失败时回退为批次时间。
        """
        try:
            from src.config import cfg

            value = str(cfg.get(cfg.statistics_time_basis))
        except Exception:
            return TimeBasis.BATCH
        return TimeBasis.ITEM if value == TimeBasis.ITEM else TimeBasis.BATCH

    @staticmethod
    def uses_item_time() -> bool:
        """当前是否使用逐件入库时间口径。"""
        return TimeBasis.current() == TimeBasis.ITEM

    @staticmethod
    def current_month_start() -> datetime:
        """返回当前自然月 1 日 00:00:00。"""
        today = datetime.now()
        return datetime(today.year, today.month, 1)
