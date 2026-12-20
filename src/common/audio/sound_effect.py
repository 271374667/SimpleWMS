from enum import Enum


class SoundEffect(Enum):
    """音效枚举，值对应 ``assets/sounds`` 下的 WAV 文件名。

    Note:
        ``ERROR`` 与 ``SCAN_ERROR`` 指向同一个低电量提示音文件，按设计共用。
    """

    CLICK = "mc_click.wav"
    CARD_CLICK = "mc_card_click.wav"
    ROW_SELECT = "mc_row_select.wav"
    HEADER_RESIZE = "mc_header_resize.wav"
    INPUT_FOCUS = "mc_input_focus.wav"
    SPIN_STEP = "mc_spin_step.wav"
    NAV = "mc_nav.wav"
    SIDEBAR_OPEN = "mc_sidebar_open.wav"
    SIDEBAR_CLOSE = "mc_sidebar_close.wav"
    EXPAND_ON = "mc_expand_on.wav"
    EXPAND_OFF = "mc_expand_off.wav"
    COMBO_OPEN = "mc_combo_open.wav"
    SLIDER_GRAB = "mc_slider_grab.wav"
    SLIDER_TICK = "mc_slider_tick.wav"
    SLIDER_RELEASE = "mc_slider_release.wav"
    SWITCH_ON = "mc_switch_on.wav"
    SWITCH_OFF = "mc_switch_off.wav"
    CHECK_ON = "mc_check_on.wav"
    CHECK_OFF = "mc_check_off.wav"
    OPTION_SELECT = "mc_option_select.wav"
    MENU_OPEN = "mc_menu_open.wav"
    SCAN_SUCCESS = "mc_scan_success.wav"
    SCAN_ERROR = "mc_error.wav"
    SUCCESS = "mc_success.wav"
    QUESTION = "mc_question.wav"
    SWITCH = "mc_switch.wav"
    DROP = "mc_drop.wav"
    CLEAR = "mc_clear.wav"
    ERROR = "mc_error.wav"
