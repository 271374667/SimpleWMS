from enum import Enum


class SoundEffect(Enum):
    """音效枚举，值对应 ``assets/sounds`` 下的 WAV 文件名。

    Note:
        ``ERROR`` 与 ``SCAN_ERROR`` 指向同一个低电量提示音文件，按设计共用。
    """

    CLICK = "glass_click.wav"
    SCAN_SUCCESS = "glass_scan_success.wav"
    SCAN_ERROR = "low_power_warning.wav"
    SUCCESS = "glass_success.wav"
    QUESTION = "glass_question.wav"
    SWITCH = "glass_switch.wav"
    DROP = "glass_drop.wav"
    CLEAR = "glass_clear.wav"
    ERROR = "low_power_warning.wav"
