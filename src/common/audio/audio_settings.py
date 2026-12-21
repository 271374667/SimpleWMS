from dataclasses import dataclass


@dataclass(frozen=True)
class AudioSettings:
    """音频设置快照。

    Attributes:
        sound_enabled: 是否启用按键/操作音效。
        voice_enabled: 是否启用语音播报。
        sound_volume: 音效音量，范围 0-100。
        voice_volume: 语音音量，范围 0-100。
        output_device_id: 音频输出设备 id，空字符串表示系统默认。
    """

    sound_enabled: bool = True
    voice_enabled: bool = True
    sound_volume: int = 70
    voice_volume: int = 100
    output_device_id: str = ""
