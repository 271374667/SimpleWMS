import os
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import loguru
from PySide6.QtCore import QObject, Signal

from src.common.audio.audio_settings import AudioSettings
from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer
from src.common.audio.speech_text import SpeechText
from src.common.audio.tts_engine import TtsEngine
from src.config import cfg
from src.core.constant import SOUND_DIR, TTS_CACHE_DIR, TTS_MODEL_DIR


class _SpeechNotifier(QObject):
    """把后台合成完成的语音路径通过 Qt 信号交回主线程播放。"""

    ready = Signal(str)


@dataclass(frozen=True)
class _SpeechJob:
    """后台语音合成任务。"""

    text: str
    token: int


class AudioService:
    """项目级音频门面（单例）：读取配置并协调音效播放与整句语音合成。

    语音合成在后台线程执行（最新播报优先、预取任务低优先级），通过 Qt 信号回到主线程播放；
    合成结果写入磁盘缓存，同一句话后续直接播放。所有音频调用都在内部吸收异常并记录日志，
    绝不向业务层抛异常；离屏测试环境（``QT_QPA_PLATFORM=offscreen``）自动禁用实际播放。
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
        self._tts_engine: TtsEngine | None = None
        self._player: SoundPlayer | None = None
        self._backend_ready = False
        self._speech_thread: threading.Thread | None = None
        self._condition = threading.Condition()
        self._latest_speak: _SpeechJob | None = None
        self._pending_prefetch: deque[str] = deque()
        self._speak_token = 0
        self._shutdown = False
        self._notifier: _SpeechNotifier | None = None
        self._initialize_backend()
        self.reload_settings()

    def _initialize_backend(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
            loguru.logger.debug("离屏环境，音频功能已禁用")
            return
        try:
            self._tts_engine = TtsEngine(TTS_MODEL_DIR, TTS_CACHE_DIR)
            self._player = SoundPlayer(SOUND_DIR)
            self._backend_ready = bool(
                self._player.is_available
                or (self._tts_engine is not None and self._tts_engine.is_available)
            )
            if self._tts_engine is not None and self._tts_engine.is_available:
                self._notifier = _SpeechNotifier()
                self._notifier.ready.connect(self._on_speech_ready)
                self._speech_thread = threading.Thread(
                    target=self._speech_loop,
                    name="AudioSpeechWorker",
                    daemon=True,
                )
                self._speech_thread.start()
        except Exception as error:  # 音频后端初始化失败不能影响主程序启动
            loguru.logger.warning(f"音频后端初始化失败，已降级为静音: {error}")
            self._tts_engine = None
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

    def speak(self, text: str) -> None:
        """播报一句中文文本（后台合成，最新播报优先）。

        Args:
            text: 完整中文句子。
        """
        if not self._backend_ready or not self._settings.voice_enabled or not text:
            return
        self._speak_text(text)

    def _speak_text(self, text: str) -> None:
        if (
            not self._backend_ready
            or self._player is None
            or self._tts_engine is None
            or not text
        ):
            return
        try:
            cached = self._tts_engine.ensure_cached(text)
            if cached is not None:
                self._player.play_wav(cached, self._settings.voice_volume)
                return
            if not self._tts_engine.is_available:
                loguru.logger.warning("语音合成模型不可用，跳过播报")
                return
            with self._condition:
                self._speak_token += 1
                self._latest_speak = _SpeechJob(text=text, token=self._speak_token)
                self._condition.notify()
        except Exception as error:
            loguru.logger.warning(f"语音播报失败: {error}")

    def prefetch(self, text: str) -> None:
        """预合成整句到缓存（不播放），用于确认框弹出前提前准备。

        Args:
            text: 完整中文句子。
        """
        if not self._backend_ready or not self._settings.voice_enabled or not text:
            return
        try:
            if self._tts_engine is None or not self._tts_engine.is_available:
                return
            if self._tts_engine.ensure_cached(text) is not None:
                return
            with self._condition:
                if self._shutdown:
                    return
                if (
                    self._latest_speak is not None
                    and self._latest_speak.text == text
                ):
                    return
                if text not in self._pending_prefetch:
                    if len(self._pending_prefetch) < 4:
                        self._pending_prefetch.append(text)
                    self._condition.notify()
        except Exception as error:
            loguru.logger.warning(f"预合成语音失败: {error}")

    def _speech_loop(self) -> None:
        engine = self._tts_engine
        if engine is None:
            return
        while True:
            with self._condition:
                while (
                    not self._shutdown
                    and self._latest_speak is None
                    and not self._pending_prefetch
                ):
                    self._condition.wait()
                if self._shutdown:
                    return
                job: _SpeechJob | None
                is_speak: bool
                if self._latest_speak is not None:
                    job = self._latest_speak
                    self._latest_speak = None
                    is_speak = True
                else:
                    job = _SpeechJob(text=self._pending_prefetch.popleft(), token=0)
                    is_speak = False
            if job is None:
                continue
            try:
                path = engine.synthesize_to_wav(job.text)
            except Exception as error:  # 后台合成异常不能终止工作线程
                loguru.logger.warning(f"后台语音合成异常: {error}")
                path = None
            if path is None or not is_speak:
                continue
            with self._condition:
                stale = self._shutdown or job.token != self._speak_token
            if stale:
                continue
            notifier = self._notifier
            if notifier is not None:
                notifier.ready.emit(str(path))

    def _on_speech_ready(self, path_str: str) -> None:
        if not self._backend_ready or self._player is None:
            return
        if not self._settings.voice_enabled:
            return
        try:
            self._player.play_wav(Path(path_str), self._settings.voice_volume)
        except Exception as error:
            loguru.logger.warning(f"播放语音失败: {error}")

    def test_voice(self) -> None:
        """设置页试听：即使语音开关关闭也尝试播放测试句。"""
        self._speak_text(SpeechText.SYS_VOICE_ON)

    def shutdown(self) -> None:
        """停止所有播放、结束后台合成线程并释放资源。"""
        with self._condition:
            self._shutdown = True
            self._latest_speak = None
            self._pending_prefetch.clear()
            self._condition.notify_all()
        thread = self._speech_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        if self._player is not None:
            try:
                self._player.stop_all()
            except Exception as error:
                loguru.logger.warning(f"停止音频播放失败: {error}")
        self._backend_ready = False
