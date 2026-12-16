from datetime import datetime


class BatchSerialNumberLimitError(ValueError):
    """批次序号超过 999 上限时抛出的异常。"""


def sort_serial_number(serial_number_list: list[str]) -> list[str]:
    # 支持 9 位批次号（YYYYMMNNN）和 11 位波次号（YYYYMMDDNNN）
    # 统一按前缀数字降序、序号降序排列
    if not serial_number_list:
        return serial_number_list
    sample = serial_number_list[0]
    if len(sample) >= 11:

        def key_fn(x: str) -> tuple[int, int]:
            return (-int(x[:8]), -int(x[8:]))

    else:

        def key_fn(x: str) -> tuple[int, int]:
            return (-int(x[:6]), -int(x[6:]))

    return sorted(serial_number_list, key=key_fn)


def gen_serial_number(serial_number: int) -> str:
    today = datetime.today()
    return f"{today.year}{today.month:02d}{serial_number:03d}"


def parser_serial_number_to_int(serial_number: str) -> int:
    if len(serial_number) not in (9, 11):
        raise ValueError(
            f"序列号长度不正确，必须为 9 位（批次）或 11 位（波次），"
            f"当前长度为 {len(serial_number)}，内容：{serial_number}"
        )
    return int(serial_number[-3:])
