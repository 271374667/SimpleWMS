import json
import logging
from dataclasses import dataclass
from pathlib import Path

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _VoiceFragment:
    """清单中的单个语音片段元信息。

    Attributes:
        key: 片段键。
        text: 片段对应的中文文本。
        file: 片段 WAV 文件名（相对音库目录）。
    """

    key: str
    text: str
    file: str


class VoiceManifest:
    """语音片段清单（``manifest.json``）的解析与查询门面。

    Attributes:
        version: 音库版本号。
        sample_rate: 采样率。
        sample_width: 单采样字节数（16-bit 为 2）。
        channels: 声道数。
        directory: 音库所在目录。
        fragments: 片段键到片段元信息的映射。
    """

    def __init__(
        self,
        version: str,
        sample_rate: int,
        sample_width: int,
        channels: int,
        directory: Path,
        fragments: dict[str, _VoiceFragment],
    ) -> None:
        self.version = version
        self.sample_rate = sample_rate
        self.sample_width = sample_width
        self.channels = channels
        self.directory = directory
        self.fragments = fragments

    @classmethod
    def load(cls, directory: Path) -> "VoiceManifest | None":
        """从目录加载 ``manifest.json``。

        Args:
            directory: 音库目录，需包含 ``manifest.json``。

        Returns:
            解析成功时返回清单对象；文件缺失或格式非法时返回 ``None`` 并记录日志。
        """
        manifest_path = directory / "manifest.json"
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            _logger.warning("未找到语音片段清单: %s", manifest_path)
            return None
        except (OSError, json.JSONDecodeError) as error:
            _logger.warning("读取语音片段清单失败: %s (%s)", manifest_path, error)
            return None

        try:
            version = str(data["version"])
            fmt = data["format"]
            sample_rate = int(fmt["sample_rate"])
            sample_width = int(fmt["sample_width"])
            channels = int(fmt["channels"])
            raw_fragments = data["fragments"]
            if not isinstance(raw_fragments, dict):
                raise TypeError("fragments 必须为对象")
            fragments: dict[str, _VoiceFragment] = {}
            for key, item in raw_fragments.items():
                if not isinstance(item, dict):
                    raise TypeError(f"片段 {key} 必须为对象")
                fragments[str(key)] = _VoiceFragment(
                    key=str(key),
                    text=str(item["text"]),
                    file=str(item["file"]),
                )
        except (KeyError, TypeError, ValueError) as error:
            _logger.warning("语音片段清单格式错误: %s (%s)", manifest_path, error)
            return None

        if not fragments:
            _logger.warning("语音片段清单为空: %s", manifest_path)
            return None
        if sample_rate <= 0 or sample_width not in (1, 2, 4) or channels <= 0:
            _logger.warning(
                "语音片段清单音频格式非法: sr=%s width=%s channels=%s",
                sample_rate,
                sample_width,
                channels,
            )
            return None
        return cls(
            version=version,
            sample_rate=sample_rate,
            sample_width=sample_width,
            channels=channels,
            directory=directory,
            fragments=fragments,
        )

    def get(self, key: str) -> _VoiceFragment | None:
        """按片段键获取片段元信息。

        Args:
            key: 片段键。

        Returns:
            对应片段元信息；不存在时返回 ``None``。
        """
        return self.fragments.get(key)
