import os

import loguru
from PySide6.QtMultimedia import QMediaDevices

from src.common.audio.audio_settings import AudioSettings
from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer
from src.common.audio.speech_text import SpeechText
from src.common.audio.system_tts import SystemTts
from src.config import cfg
from src.core.constant import SOUND_DIR


class AudioService:
    """项目级音频门面（单例）：读取配置并协调音效播放与系统语音播报。

    语音播报使用 PySide6 自带的 QtTextToSpeech 调用 Windows 系统中文语音
    （优先 WinRT 引擎的 Microsoft Yaoyao，语速 1.15×），无需模型文件与后台合成线程。
    所有音频调用都在内部吸收异常并记录日志，绝不向业务层抛异常；
    离屏测试环境（``QT_QPA_PLATFORM=offscreen``）自动禁用实际播放。
    """

    _instance: "AudioService | None" = None

    @classmethod
    def instance(cls) -> "AudioService":
        """获取全局唯一实例。"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """关闭并丢弃全局实例（主要用于测试隔离）。"""
        if cls._instance is not None:
            cls._instance.shutdown()
            cls._instance = None

    def __init__(self) -> None:
        self._settings = AudioSettings()
        self._tts: SystemTts | None = None
        self._player: SoundPlayer | None = None
        self._backend_ready = False
        self._audio_device_missing = False
        self._initialize_backend()
        self.reload_settings()

    @staticmethod
    def has_audio_output_device() -> bool:
        """检测系统是否存在可用的音频输出设备。

        Returns:
            默认音频输出设备有效时返回 True。
        """
        try:
            device = QMediaDevices.defaultAudioOutput()
        except Exception as error:  # 设备探测失败按无设备处理
            loguru.logger.warning(f"检测音频输出设备失败: {error}")
            return False
        return not device.isNull()

    @staticmethod
    def _disable_audio_settings() -> None:
        """在配置中关闭音效与语音播报并持久化。"""
        cfg.set(cfg.sound_enabled, False)
        cfg.set(cfg.voice_enabled, False)

    def _initialize_backend(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
            loguru.logger.debug("离屏环境，音频功能已禁用")
            return
        if not self.has_audio_output_device():
            self._audio_device_missing = True
            self._disable_audio_settings()
            loguru.logger.warning("未检测到可用的音频输出设备，已禁用音效与语音播报")
            return
        try:
            self._player = SoundPlayer(SOUND_DIR)
            self._tts = SystemTts()
            self._backend_ready = bool(
                self._player.is_available or self._tts.is_available
            )
            if not self._tts.is_available:
                loguru.logger.warning("系统语音不可用，已降级为仅音效")
        except Exception as error:  # 音频后端初始化失败不能影响主程序启动
            loguru.logger.warning(f"音频后端初始化失败，已降级为静音: {error}")
            self._tts = None
            self._player = None
            self._backend_ready = False

    @property
    def is_ready(self) -> bool:
        """音频后端是否可用。"""
        return self._backend_ready

    @property
    def is_audio_device_missing(self) -> bool:
        """是否因缺少可用音频输出设备而禁用了音效与语音播报。"""
        return self._audio_device_missing

    @property
    def settings(self) -> AudioSettings:
        """当前生效的音频设置快照。"""
        return self._settings

    def reload_settings(self) -> None:
        """从全局配置读取最新音频设置。"""
        self._settings = AudioSettings(
            sound_enabled=bool(cfg.get(cfg.sound_enabled)),
            voice_enabled=bool(cfg.get(cfg.voice_enabled)),
            sound_volume=int(cfg.get(cfg.sound_volume)),
            voice_volume=int(cfg.get(cfg.voice_volume)),
        )
        self._apply_voice_settings()

    def apply_settings(self, settings: AudioSettings) -> None:
        """直接应用一份音频设置快照。

        Args:
            settings: 音频设置。
        """
        self._settings = settings
        self._apply_voice_settings()

    def _apply_voice_settings(self) -> None:
        """把当前语音音量同步到系统语音引擎。"""
        tts = self._tts
        if tts is None or not tts.is_available:
            return
        try:
            tts.set_volume(self._settings.voice_volume)
        except Exception as error:
            loguru.logger.warning(f"设置系统语音音量失败: {error}")

    def play_effect(self, effect: SoundEffect) -> None:
        """播放通用音效。

        Args:
            effect: 音效枚举。
        """
        if not self._backend_ready or self._player is None:
            return
        if not self._settings.sound_enabled:
            return
        try:
            self._player.play(effect, self._settings.sound_volume)
        except Exception as error:
            loguru.logger.warning(f"播放音效失败({effect.name}): {error}")

    def play_scan_result(self, is_success: bool) -> None:
        """逐件播放扫码/退货录入结果音效（每件一次，不合并）。

        Args:
            is_success: 成功为 ``True``，失败为 ``False``。
        """
        if not self._backend_ready or self._player is None:
            return
        if not self._settings.sound_enabled:
            return
        try:
            self._player.enqueue_scan_result(is_success, self._settings.sound_volume)
        except Exception as error:
            loguru.logger.warning(f"播放扫码结果音效失败: {error}")

    def speak(self, text: str) -> None:
        """通过系统语音播报一句中文文本（新播报打断旧播报）。

        Args:
            text: 完整中文句子。
        """
        if not self._backend_ready or not self._settings.voice_enabled or not text:
            return
        self._speak_text(text)

    def _speak_text(self, text: str) -> None:
        if (
            not self._backend_ready
            or self._tts is None
            or not self._tts.is_available
            or not text
        ):
            return
        try:
            self._tts.say(text)
        except Exception as error:
            loguru.logger.warning(f"语音播报失败: {error}")

    def prefetch(self, text: str) -> None:
        """预合成语音的兼容接口（系统语音即时播报，无需预合成缓存）。

        Args:
            text: 完整中文句子（当前实现忽略该参数）。
        """
        return None

    def test_voice(self) -> None:
        """设置页试听：即使语音开关关闭也尝试播放测试句。"""
        self._speak_text(SpeechText.SYS_VOICE_ON)

    def shutdown(self) -> None:
        """停止所有播放并释放音频资源。"""
        if self._tts is not None:
            try:
                self._tts.shutdown()
            except Exception as error:
                loguru.logger.warning(f"关闭系统语音失败: {error}")
        if self._player is not None:
            try:
                self._player.stop_all()
            except Exception as error:
                loguru.logger.warning(f"停止音频播放失败: {error}")
        self._backend_ready = False
