"""基于 QtTextToSpeech 的 Windows 系统语音播报引擎。"""

import loguru
from PySide6.QtCore import QLocale, QObject
from PySide6.QtTextToSpeech import QTextToSpeech, QVoice


class SystemTts(QObject):
    """Windows 系统语音引擎（QtTextToSpeech，优先 WinRT 引擎与瑶瑶语音）。

    使用 PySide6 自带的 QtTextToSpeech 调用系统中文语音，无需额外模型文件与第三方依赖。
    优先选择 ``winrt`` 引擎的 ``Microsoft Yaoyao``；若本机缺少该语音或引擎不可用，
    依次回落到其他 winrt/sapi 中文语音；全部不可用时保持静默，由 ``AudioService`` 降级为仅音效。

    Attributes:
        ENGINE_PRIORITY: 优先尝试的 QtTextToSpeech 引擎名称顺序。
        PREFERRED_VOICES: 优先选择的系统语音名称顺序。
        SPEAKING_RATE: 目标播报倍速（相对系统原速），固定为 1.15 倍。
        RATE: QtTextToSpeech 语速值：WinRT 插件按 ``1 + 5 * rate`` 映射到原生 SpeakingRate，
            因此 1.15 倍速对应 ``rate = (1.15 - 1) / 5 = 0.03``。
        TARGET_LOCALE: 默认目标区域，用于挑选中文语音。
    """

    ENGINE_PRIORITY: tuple[str, ...] = ("winrt", "sapi")
    PREFERRED_VOICES: tuple[str, ...] = ("Microsoft Yaoyao",)
    SPEAKING_RATE: float = 1.15
    RATE: float = (SPEAKING_RATE - 1.0) / 5.0
    TARGET_LOCALE: QLocale = QLocale(QLocale.Language.Chinese, QLocale.Country.China)

    def __init__(self) -> None:
        super().__init__()
        self._tts: QTextToSpeech | None = None
        self._engine_name: str = ""
        self._voice_name: str = ""
        self._init_engine()

    def _init_engine(self) -> None:
        """按优先级尝试初始化 QtTextToSpeech 引擎并选中中文语音。"""
        try:
            available_engines = QTextToSpeech.availableEngines()
        except Exception as error:  # 初始化失败不能影响主程序启动
            loguru.logger.warning(f"读取系统语音引擎失败: {error}")
            return
        for engine_name in self.ENGINE_PRIORITY:
            if engine_name not in available_engines:
                continue
            tts: QTextToSpeech | None = None
            try:
                tts = QTextToSpeech(engine_name)
                tts.setParent(self)
                if tts.state() == QTextToSpeech.State.Error:
                    loguru.logger.warning(
                        f"系统语音引擎不可用({engine_name}): {tts.errorString()}"
                    )
                    tts.deleteLater()
                    continue
                voice = self._select_voice(tts)
                if voice is None:
                    loguru.logger.warning(f"系统语音引擎缺少中文语音: {engine_name}")
                    tts.deleteLater()
                    continue
                tts.setVoice(voice)
                tts.setRate(self.RATE)
            except Exception as error:
                loguru.logger.warning(f"初始化系统语音引擎失败({engine_name}): {error}")
                if tts is not None:
                    tts.deleteLater()
                continue
            self._tts = tts
            self._engine_name = engine_name
            self._voice_name = voice.name()
            loguru.logger.info(
                f"系统语音已就绪: 引擎={engine_name}，语音={self._voice_name}"
            )
            return
        loguru.logger.warning("未找到可用的 Windows 中文系统语音，语音播报已禁用")

    def _select_voice(self, tts: QTextToSpeech) -> QVoice | None:
        """从引擎可用语音中挑选瑶瑶，找不到时回落为任一中文语音。

        Args:
            tts: 已创建的 QtTextToSpeech 实例。

        Returns:
            选中的 ``QVoice``；没有中文语音时返回 ``None``。
        """
        voices = list(tts.availableVoices())
        for preferred_name in self.PREFERRED_VOICES:
            for voice in voices:
                if voice.name() == preferred_name:
                    return voice
        fallback = None
        for voice in voices:
            if voice.locale() != self.TARGET_LOCALE:
                continue
            return voice
        for voice in voices:
            if voice.locale().language() == QLocale.Language.Chinese:
                fallback = voice
                break
        return fallback

    @property
    def is_available(self) -> bool:
        """引擎与中文语音是否可用。"""
        return self._tts is not None

    @property
    def engine_name(self) -> str:
        """当前使用的 QtTextToSpeech 引擎名称。"""
        return self._engine_name

    @property
    def voice_name(self) -> str:
        """当前使用的系统语音名称。"""
        return self._voice_name

    def set_volume(self, volume: int) -> None:
        """设置语音音量。

        Args:
            volume: 音量百分比，范围 0-100。
        """
        if self._tts is None:
            return
        clamped = max(0, min(100, volume))
        self._tts.setVolume(clamped / 100.0)

    def say(self, text: str) -> None:
        """播报一句文本，新播报打断当前播报。

        Args:
            text: 完整中文句子。
        """
        if self._tts is None or not text:
            return
        self._tts.stop()
        self._tts.say(text)

    def stop(self) -> None:
        """停止当前播报。"""
        if self._tts is not None:
            self._tts.stop()

    def shutdown(self) -> None:
        """停止播报并释放 QtTextToSpeech 资源。"""
        tts = self._tts
        self._tts = None
        self._engine_name = ""
        self._voice_name = ""
        if tts is not None:
            try:
                tts.stop()
                tts.deleteLater()
            except Exception as error:
                loguru.logger.warning(f"关闭系统语音引擎失败: {error}")
