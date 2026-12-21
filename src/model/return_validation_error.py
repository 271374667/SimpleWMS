"""退货整批校验失败的领域异常。"""

from src.core.value_object import ReturnFailure


class ReturnValidationError(Exception):
    """表示退货批次未通过整批校验，整批取消且未写入数据库。

    Attributes:
        failures: 未通过校验的记录清单，供界面展示失败明细。
    """

    def __init__(self, failures: list[ReturnFailure]) -> None:
        self.failures: list[ReturnFailure] = failures
        preview = "；".join(
            f"{failure.ean13}：{failure.reason}" for failure in failures[:5]
        )
        if len(failures) > 5:
            preview += "……"
        super().__init__(
            f"共 {len(failures)} 件商品未通过退货校验，已整批取消本次退货：{preview}"
        )
