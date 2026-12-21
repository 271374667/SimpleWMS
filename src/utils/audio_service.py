import os

import loguru
from PySide6.QtMultimedia import QAudioDevice, QMediaDevices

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
    def _device_id_of(device: QAudioDevice) -> str:
        """读取音频输出设备的稳定 id 字符串。

        Args:
            device: 音频输出设备。

        Returns:
            解码后的设备 id。
        """
        return bytes(device.id()).decode("utf-8", errors="replace")

    @staticmethod
    def has_audio_output_device() -> bool:
        """检测系统是否存在可用的音频输出设备。

        Returns:
            存在至少一个有效的音频输出设备时返回 True。
        """
        try:
            devices = QMediaDevices.audioOutputs()
        except Exception as error:  # 设备探测失败按无设备处理
            loguru.logger.warning(f"检测音频输出设备失败: {error}")
            return False
        return any(not device.isNull() for device in devices)

    @staticmethod
    def list_audio_output_devices() -> list[tuple[str, str]]:
        """列出可用音频输出设备。

        Returns:
            (设备 id, 显示名称) 列表，系统默认设备不包含在内（由界面单独提供默认项）。
        """
        try:
            devices = QMediaDevices.audioOutputs()
        except Exception as error:
            loguru.logger.warning(f"读取音频输出设备列表失败: {error}")
            return []
        result: list[tuple[str, str]] = []
        for device in devices:
            if device.isNull():
                continue
            device_id = AudioService._device_id_of(device)
            result.append((device_id, device.description() or device_id))
        return result

    @staticmethod
    def resolve_audio_output_device(device_id: str) -> QAudioDevice | None:
        """根据设备 id 解析音频输出设备，找不到时回退系统默认设备。

        Args:
            device_id: 目标设备 id，空字符串表示系统默认。

        Returns:
            可用的音频输出设备；没有任何有效设备时返回 None。
        """
        try:
            outputs = [device for device in QMediaDevices.audioOutputs() if not device.isNull()]
        except Exception as error:
            loguru.logger.warning(f"读取音频输出设备列表失败: {error}")
            return None
        if device_id:
            for device in outputs:
                if AudioService._device_id_of(device) == device_id:
                    return device
            loguru.logger.warning(f"所选音频输出设备不存在，已回退系统默认: {device_id}")
        try:
            default_device = QMediaDevices.defaultAudioOutput()
        except Exception as error:
            loguru.logger.warning(f"读取默认音频输出设备失败: {error}")
            default_device = None
        if default_device is not None and not default_device.isNull():
            return default_device
        return outputs[0] if outputs else None

    def _initialize_backend(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
            loguru.logger.debug("离屏环境，音频功能已禁用")
            return
        if not self.has_audio_output_device():
            self._audio_device_missing = True
            loguru.logger.warning("未检测到可用的音频输出设备，已禁用音效与语音播报")
            return
        try:
            device_id = str(cfg.get(cfg.audio_output_device) or "")
            device = self.resolve_audio_output_device(device_id)
            self._player = SoundPlayer(SOUND_DIR, device)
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
            output_device_id=str(cfg.get(cfg.audio_output_device) or ""),
        )
        self._apply_voice_settings()
        self._apply_output_device()

    def apply_settings(self, settings: AudioSettings) -> None:
        """直接应用一份音频设置快照。

        Args:
            settings: 音频设置。
        """
        self._settings = settings
        self._apply_voice_settings()
        self._apply_output_device()

    def _apply_output_device(self) -> None:
        """把当前音频设置中的输出设备同步到音效播放器。"""
        player = self._player
        if player is None:
            return
        device = self.resolve_audio_output_device(self._settings.output_device_id)
        if device is None:
            return
        try:
            player.set_audio_device(device)
        except Exception as error:
            loguru.logger.warning(f"切换音频输出设备失败: {error}")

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
