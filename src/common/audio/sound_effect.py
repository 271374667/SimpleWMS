from enum import Enum


class SoundEffect(Enum):
    """音效枚举，值对应 ``assets/sounds`` 下的 WAV 文件名。

    Note:
        ``ERROR`` 与 ``SCAN_ERROR`` 指向同一个低电量提示音文件，按设计共用。
    """

    CLICK = "glass_click.wav"
    NAV = "glass_nav.wav"
    EXPAND_ON = "glass_expand_on.wav"
    EXPAND_OFF = "glass_expand_off.wav"
    COMBO_OPEN = "glass_combo_open.wav"
    SLIDER_GRAB = "glass_slider_grab.wav"
    SLIDER_RELEASE = "glass_slider_release.wav"
    SWITCH_ON = "glass_switch_on.wav"
    SWITCH_OFF = "glass_switch_off.wav"
    CHECK_ON = "glass_check_on.wav"
    CHECK_OFF = "glass_check_off.wav"
    OPTION_SELECT = "glass_option_select.wav"
    MENU_OPEN = "glass_menu_open.wav"
    SCAN_SUCCESS = "glass_scan_success.wav"
    SCAN_ERROR = "low_power_warning.wav"
    SUCCESS = "glass_success.wav"
    QUESTION = "glass_question.wav"
    SWITCH = "glass_switch.wav"
    DROP = "glass_drop.wav"
    CLEAR = "glass_clear.wav"
    ERROR = "low_power_warning.wav"
