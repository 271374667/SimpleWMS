from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QAbstractButton, QApplication

from src.common.audio.sound_effect import SoundEffect
from src.utils.audio_service import AudioService


class AudioClickFilter(QObject):
    """应用级鼠标点击事件过滤器：为普通按钮点击播放轻量音效。

    只响应可用按钮上的鼠标左键抬起（且指针仍在按钮范围内），不监听键盘与扫码枪输入。
    """

    def __init__(self, app: QApplication) -> None:
        """安装事件过滤器到应用实例。

        Args:
            app: Qt 应用实例。
        """
        super().__init__()
        self._app = app
        app.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """捕获按钮左键点击并播放 ``CLICK`` 音效。

        Args:
            watched: 事件目标对象。
            event: 事件对象。

        Returns:
            始终返回 ``False``，不拦截原始事件。
        """
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and isinstance(watched, QAbstractButton)
            and isinstance(event, QMouseEvent)
        ):
            if (
                event.button() == Qt.MouseButton.LeftButton
                and watched.isEnabled()
                and watched.rect().contains(event.position().toPoint())
            ):
                AudioService.instance().play_effect(SoundEffect.CLICK)
        return super().eventFilter(watched, event)
