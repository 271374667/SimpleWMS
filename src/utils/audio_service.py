import os

import loguru

from src.common.audio.audio_settings import AudioSettings
from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer
from src.common.audio.speech_text import SpeechText
from src.common.audio.voice_assembler import VoiceAssembler
from src.config import cfg
from src.core.constant import SOUND_DIR, VOICE_CACHE_DIR, VOICE_DIR


class AudioService:
    """项目级音频门面（单例）：读取配置并协调音效与语音片段拼接播放。

    所有音频调用都在内部吸收异常并记录日志，绝不向业务层抛异常；
    离屏测试环境（``QT_QPA_PLATFORM=offscreen``）自动禁用实际播放，避免测试发声或依赖声卡。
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
        self._assembler: VoiceAssembler | None = None
        self._player: SoundPlayer | None = None
        self._backend_ready = False
        self._initialize_backend()
        self.reload_settings()

    def _initialize_backend(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
            loguru.logger.debug("离屏环境，音频功能已禁用")
            return
        try:
            self._assembler = VoiceAssembler(VOICE_DIR, VOICE_CACHE_DIR)
            self._player = SoundPlayer(SOUND_DIR)
            self._backend_ready = bool(
                self._player.is_available
                or (self._assembler is not None and self._assembler.is_ready)
            )
        except Exception as error:  # 音频后端初始化失败不能影响主程序启动
            loguru.logger.warning(f"音频后端初始化失败，已降级为静音: {error}")
            self._assembler = None
            self._player = None
            self._backend_ready = False

    @property
    def is_ready(self) -> bool:
        """音频后端是否可用。"""
        return self._backend_ready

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

    def apply_settings(self, settings: AudioSettings) -> None:
        """直接应用一份音频设置快照。

        Args:
            settings: 音频设置。
        """
        self._settings = settings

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

    def speak(self, segments: list[str]) -> None:
        """拼接并播放一段语音（打断上一条语音）。

        Args:
            segments: 片段键序列。
        """
        if not self._backend_ready or self._player is None or self._assembler is None:
            return
        if not self._settings.voice_enabled or not segments:
            return
        try:
            path = self._assembler.assemble(segments)
            if path is not None:
                self._player.play_wav(path, self._settings.voice_volume)
            else:
                loguru.logger.warning(f"语音片段缺失，跳过播报: {segments}")
        except Exception as error:
            loguru.logger.warning(f"语音播报失败: {error}")

    def prefetch(self, segments: list[str]) -> None:
        """预拼接整句到缓存（不播放），用于确认框弹出前提前准备。

        Args:
            segments: 片段键序列。
        """
        if not self._backend_ready or self._assembler is None or not segments:
            return
        if not self._settings.voice_enabled:
            return
        try:
            self._assembler.prefetch(segments)
        except Exception as error:
            loguru.logger.warning(f"预拼接语音失败: {error}")

    def test_voice(self) -> None:
        """设置页试听：即使语音开关关闭也尝试播放测试句。"""
        if not self._backend_ready or self._player is None or self._assembler is None:
            return
        try:
            path = self._assembler.assemble(SpeechText.fixed(SpeechText.SYS_VOICE_ON))
            if path is not None:
                self._player.play_wav(path, self._settings.voice_volume)
            else:
                loguru.logger.warning("试听语音片段缺失")
        except Exception as error:
            loguru.logger.warning(f"试听语音失败: {error}")

    def shutdown(self) -> None:
        """停止所有播放并释放可用资源。"""
        if self._player is not None:
            try:
                self._player.stop_all()
            except Exception as error:
                loguru.logger.warning(f"停止音频播放失败: {error}")
        self._backend_ready = False
