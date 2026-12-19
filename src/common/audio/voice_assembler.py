import hashlib
import logging
import os
import wave
from pathlib import Path

from src.common.audio.voice_manifest import VoiceManifest

_logger = logging.getLogger(__name__)


class VoiceAssembler:
    """将语音片段按顺序拼接为完整句子并缓存为 WAV 文件。

    运行时不做 TTS 合成：启动时一次性载入全部片段的 PCM 数据，拼接只是内存字节连接；
    拼好的整句写入缓存目录，重复句子直接复用缓存文件。

    Attributes:
        CACHE_LIMIT: 缓存文件数量上限。
        DEFAULT_GAP_MS: 片段间默认静音停顿（毫秒）。
    """

    CACHE_LIMIT: int = 200
    DEFAULT_GAP_MS: float = 30.0

    def __init__(
        self,
        voices_dir: Path,
        cache_dir: Path,
        *,
        gap_ms: float = DEFAULT_GAP_MS,
    ) -> None:
        """加载音库清单与全部片段 PCM 数据。

        Args:
            voices_dir: 语音片段目录（含 manifest.json 与片段 WAV）。
            cache_dir: 拼接结果缓存目录。
            gap_ms: 片段间插入的静音长度（毫秒）。
        """
        self._voices_dir = voices_dir
        self._cache_dir = cache_dir
        self._gap_ms = gap_ms
        self._manifest: VoiceManifest | None = VoiceManifest.load(voices_dir)
        self._pcm: dict[str, bytes] = {}
        self._ready = False
        self._sample_rate: int = 16000
        self._sample_width: int = 2
        self._channels: int = 1
        self._load_fragments()

    @property
    def is_ready(self) -> bool:
        """音库是否至少加载到一个有效片段。"""
        return self._ready

    @property
    def manifest_version(self) -> str:
        """当前音库版本号；未加载清单时为空字符串。"""
        return self._manifest.version if self._manifest is not None else ""

    @property
    def available_keys(self) -> set[str]:
        """已成功载入的片段键集合。"""
        return set(self._pcm.keys())

    def _load_fragments(self) -> None:
        manifest = self._manifest
        if manifest is None:
            return
        self._sample_rate = manifest.sample_rate
        self._sample_width = manifest.sample_width
        self._channels = manifest.channels
        frame_width = manifest.sample_width * manifest.channels
        for key, fragment in manifest.fragments.items():
            path = manifest.directory / fragment.file
            try:
                with wave.open(str(path), "rb") as wf:
                    if (
                        wf.getframerate() != manifest.sample_rate
                        or wf.getsampwidth() != manifest.sample_width
                        or wf.getnchannels() != manifest.channels
                    ):
                        _logger.warning("语音片段格式与清单不一致，已跳过: %s", path)
                        continue
                    raw = wf.readframes(wf.getnframes())
            except FileNotFoundError:
                _logger.warning("语音片段文件缺失，已跳过: %s", path)
                continue
            except (OSError, wave.Error) as error:
                _logger.warning("读取语音片段失败，已跳过: %s (%s)", path, error)
                continue
            if not raw or len(raw) % frame_width != 0:
                _logger.warning("语音片段数据异常，已跳过: %s", path)
                continue
            self._pcm[key] = raw
        self._ready = bool(self._pcm)
        if not self._ready:
            _logger.warning("语音片段全部加载失败，语音播报将不可用")

    def missing_keys(self, segments: list[str]) -> list[str]:
        """返回片段序列中缺失的片段键（保持顺序、去重）。

        Args:
            segments: 片段键序列。

        Returns:
            不存在或加载失败的片段键列表。
        """
        missing: list[str] = []
        for key in segments:
            if key not in self._pcm and key not in missing:
                missing.append(key)
        return missing

    def _silence_bytes(self) -> bytes:
        frames = int(round(self._sample_rate * self._gap_ms / 1000.0))
        return b"\x00" * frames * self._sample_width * self._channels

    def assemble_to_bytes(self, segments: list[str]) -> bytes | None:
        """把片段序列拼接为纯 PCM 字节流（不落盘）。

        Args:
            segments: 片段键序列。

        Returns:
            拼接后的 16-bit PCM 字节；音库不可用、片段为空或存在缺失键时返回 ``None``。
        """
        if not self._ready or not segments:
            return None
        missing = self.missing_keys(segments)
        if missing:
            _logger.warning("缺少语音片段，无法拼接: %s", ",".join(missing))
            return None
        gap = self._silence_bytes()
        parts: list[bytes] = []
        for index, key in enumerate(segments):
            if index:
                parts.append(gap)
            parts.append(self._pcm[key])
        return b"".join(parts)

    def _cache_key(self, segments: list[str]) -> str:
        version = self.manifest_version
        payload = "|".join([version, *segments])
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

    def assemble(self, segments: list[str]) -> Path | None:
        """拼接片段并返回可播放的 WAV 文件路径（命中缓存时直接复用）。

        Args:
            segments: 片段键序列。

        Returns:
            WAV 文件路径；拼接失败时返回 ``None``。
        """
        pcm = self.assemble_to_bytes(segments)
        if pcm is None:
            return None
        cache_key = self._cache_key(segments)
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path = self._cache_dir / f"{cache_key}.wav"
            if cache_path.exists():
                os.utime(cache_path, None)
                return cache_path
            temp_path = self._cache_dir / f".{cache_key}.tmp"
            with wave.open(str(temp_path), "wb") as wf:
                wf.setnchannels(self._channels)
                wf.setsampwidth(self._sample_width)
                wf.setframerate(self._sample_rate)
                wf.writeframes(pcm)
            os.replace(temp_path, cache_path)
            self._prune_cache()
            return cache_path
        except (OSError, wave.Error) as error:
            _logger.warning("写入语音缓存失败: %s", error)
            return None

    def prefetch(self, segments: list[str]) -> None:
        """后台预拼接整句到缓存（不播放）。

        Args:
            segments: 片段键序列。
        """
        self.assemble(segments)

    def _prune_cache(self) -> None:
        try:
            files = sorted(
                self._cache_dir.glob("*.wav"),
                key=lambda path: path.stat().st_mtime,
            )
        except OSError as error:
            _logger.warning("扫描语音缓存失败: %s", error)
            return
        overflow = len(files) - self.CACHE_LIMIT
        for path in files[: max(0, overflow)]:
            try:
                path.unlink()
            except OSError as error:
                _logger.warning("清理语音缓存失败: %s (%s)", path, error)
