"""金额元与分的精确换算工具。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


class Money:
    """金额单位换算工具类。"""

    _CENTS_PER_YUAN: Decimal = Decimal("100")

    @staticmethod
    def to_cents(value: float | int | str | Decimal) -> int:
        """把元金额转换为整数分，按四舍五入到分取整。

        Args:
            value: 以元为单位的金额（支持浮点数、整数、字符串或 Decimal）。

        Returns:
            以分为单位的整数金额。

        Raises:
            ValueError: 金额不是有限数值。
        """
        if isinstance(value, bool):
            raise ValueError(f"金额不能是布尔值：{value!r}")
        if isinstance(value, Decimal):
            amount = value
        else:
            amount = Decimal(str(value).strip())
        if not amount.is_finite():
            raise ValueError(f"金额必须是有限数值：{value!r}")
        cents = (amount * Money._CENTS_PER_YUAN).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        return int(cents)

    @staticmethod
    def from_cents(cents: int) -> float:
        """把整数分转换为以元为单位的浮点数（保留两位小数）。

        Args:
            cents: 以分为单位的整数金额。

        Returns:
            以元为单位的浮点数。
        """
        return float((Decimal(cents) / Money._CENTS_PER_YUAN).quantize(Decimal("0.01")))

    @staticmethod
    def cents_to_decimal(cents: int) -> Decimal:
        """把整数分转换为保留两位小数的 Decimal 元金额。

        Args:
            cents: 以分为单位的整数金额。

        Returns:
            以元为单位的 Decimal。
        """
        return (Decimal(cents) / Money._CENTS_PER_YUAN).quantize(Decimal("0.01"))
