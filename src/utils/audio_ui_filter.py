from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QDialog,
    QMenu,
    QRadioButton,
    QSlider,
    QWidget,
)

from qfluentwidgets import (
    CheckBox,
    ComboBox,
    EditableComboBox,
    ExpandSettingCard,
    NavigationAvatarWidget,
    NavigationPushButton,
    SwitchButton,
)
from qfluentwidgets.components.settings.expand_setting_card import (
    ExpandButton,
    HeaderSettingCard,
)

from src.common.audio.sound_effect import SoundEffect
from src.utils.audio_service import AudioService


class AudioUiFilter(QObject):
    """应用级界面交互音效过滤器。

    根据交互控件类型播放不同音效：按钮点击、导航切换、下拉框拉开、滑块按下/松开、
    开关开/关、复选框勾选/取消、菜单打开与菜单项选择、对话框弹出等。
    只监听鼠标/界面事件，不监听键盘输入（避免扫码枪输入时产生噪声）。
    """

    def __init__(self, app: QApplication) -> None:
        """安装事件过滤器到应用实例。

        Args:
            app: Qt 应用实例。
        """
        super().__init__()
        self._app = app
        app.installEventFilter(self)

    @staticmethod
    def _inside(widget: QWidget, event: QMouseEvent) -> bool:
        return widget.rect().contains(event.position().toPoint())

    @staticmethod
    def _find_switch(watched: QObject) -> SwitchButton | None:
        if isinstance(watched, SwitchButton):
            return watched
        if isinstance(watched, QAbstractButton) and isinstance(
            watched.parent(), SwitchButton
        ):
            return watched.parent()
        return None

    @staticmethod
    def _is_editable_combo_drop_button(watched: QObject) -> bool:
        if not isinstance(watched, QAbstractButton):
            return False
        parent = watched.parent()
        return isinstance(parent, EditableComboBox) and parent.dropButton is watched

    @staticmethod
    def _schedule_toggle_sound(
        widget: SwitchButton | CheckBox | QRadioButton,
        on_effect: SoundEffect,
        off_effect: SoundEffect,
    ) -> None:
        """在控件完成状态切换后，根据最终勾选状态播放对应音效。"""

        def _play() -> None:
            try:
                checked = bool(widget.isChecked())
            except RuntimeError:
                return
            AudioService.instance().play_effect(on_effect if checked else off_effect)

        QTimer.singleShot(0, _play)

    @staticmethod
    def _find_expand_card(watched: QObject) -> ExpandSettingCard | None:
        if isinstance(watched, HeaderSettingCard):
            parent = watched.parent()
            return parent if isinstance(parent, ExpandSettingCard) else None
        if isinstance(watched, ExpandButton):
            header = watched.parent()
            if isinstance(header, HeaderSettingCard):
                parent = header.parent()
                return parent if isinstance(parent, ExpandSettingCard) else None
        return None

    @staticmethod
    def _schedule_expand_sound(card: ExpandSettingCard) -> None:
        """在展开/收起状态切换后播放对应音效。"""

        def _play() -> None:
            try:
                expanded = bool(card.isExpand)
            except RuntimeError:
                return
            effect = (
                SoundEffect.EXPAND_ON if expanded else SoundEffect.EXPAND_OFF
            )
            AudioService.instance().play_effect(effect)

        QTimer.singleShot(0, _play)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """识别界面交互并播放对应音效。

        Args:
            watched: 事件目标对象。
            event: 事件对象。

        Returns:
            始终返回 ``False``，不拦截原始事件。
        """
        event_type = event.type()
        if event_type == QEvent.Type.ContextMenu:
            AudioService.instance().play_effect(SoundEffect.MENU_OPEN)
            return False
        if event_type == QEvent.Type.Show:
            if isinstance(watched, QDialog):
                AudioService.instance().play_effect(SoundEffect.QUESTION)
            return False
        if not isinstance(watched, QWidget) or not isinstance(event, QMouseEvent):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        if event_type == QEvent.Type.MouseButtonPress:
            if isinstance(watched, QSlider) and watched.isEnabled():
                AudioService.instance().play_effect(SoundEffect.SLIDER_GRAB)
            return False
        if event_type != QEvent.Type.MouseButtonRelease:
            return False
        if not watched.isEnabled():
            return False

        service = AudioService.instance()
        if isinstance(watched, QSlider):
            service.play_effect(SoundEffect.SLIDER_RELEASE)
            return False
        switch = self._find_switch(watched)
        if switch is not None:
            if self._inside(watched, event):
                self._schedule_toggle_sound(
                    switch, SoundEffect.SWITCH_ON, SoundEffect.SWITCH_OFF
                )
            return False
        if isinstance(watched, CheckBox):
            if self._inside(watched, event):
                self._schedule_toggle_sound(
                    watched, SoundEffect.CHECK_ON, SoundEffect.CHECK_OFF
                )
            return False
        if isinstance(watched, QRadioButton):
            if self._inside(watched, event):
                self._schedule_toggle_sound(
                    watched, SoundEffect.OPTION_SELECT, SoundEffect.OPTION_SELECT
                )
            return False
        expand_card = self._find_expand_card(watched)
        if expand_card is not None:
            if self._inside(watched, event):
                self._schedule_expand_sound(expand_card)
            return False
        if isinstance(watched, (NavigationPushButton, NavigationAvatarWidget)):
            if self._inside(watched, event):
                service.play_effect(SoundEffect.NAV)
            return False
        if isinstance(watched, ComboBox) or self._is_editable_combo_drop_button(watched):
            if self._inside(watched, event):
                service.play_effect(SoundEffect.COMBO_OPEN)
            return False
        # 弹出菜单 / 下拉框选项被点击（事件目标是菜单内部视图或其 viewport）
        if isinstance(watched.window(), QMenu):
            service.play_effect(SoundEffect.OPTION_SELECT)
            return False
        if isinstance(watched, QAbstractButton) and self._inside(watched, event):
            service.play_effect(SoundEffect.CLICK)
        return False
