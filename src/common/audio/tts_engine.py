import hashlib
import logging
import os
import threading
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx

_logger = logging.getLogger(__name__)


class TtsEngine:
    """基于 sherpa-onnx（vits-zh-hf-theresa）的中文整句语音合成与磁盘缓存。

    运行时按需合成完整句子（避免片段拼接造成的生硬与吞字），合成结果写入缓存目录并复用；
    模型只在需要时加载一次。模型目录必须为纯 ASCII 路径（kaldifst 读取 rule_fsts 的限制）。

    Attributes:
        ENGINE_VERSION: 引擎与模型版本标识，参与缓存键生成。
        MODEL_FILE: 模型目录下的 ONNX 模型文件名。
        CACHE_LIMIT: 缓存 WAV 文件数量上限。
        SID: 发音人编号。
        SPEED: 语速倍率。
    """

    ENGINE_VERSION: str = "sherpa-theresa-v1"
    MODEL_FILE: str = "theresa.onnx"
    CACHE_LIMIT: int = 300
    SID: int = 0
    SPEED: float = 0.85
    TARGET_RMS: float = 0.17
    PEAK_LIMIT: float = 0.95
    TRIM_THRESHOLD: float = 0.012
    LEAD_PAD_SEC: float = 0.006
    TAIL_PAD_SEC: float = 0.025
    EDGE_FADE_SEC: float = 0.003
    RULE_FSTS: tuple[str, ...] = (
        "date.fst",
        "number.fst",
        "phone.fst",
        "new_heteronym.fst",
    )

    def __init__(self, model_dir: Path, cache_dir: Path) -> None:
        """记录模型与缓存目录，并检查模型是否具备加载条件。

        Args:
            model_dir: sherpa-onnx 模型目录。
            cache_dir: 合成 WAV 缓存目录。
        """
        self._model_dir = model_dir
        self._cache_dir = cache_dir
        self._tts: sherpa_onnx.OfflineTts | None = None
        self._lock = threading.Lock()
        self._available = False
        self._check_model()

    def _check_model(self) -> None:
        model_dir = self._model_dir
        if not model_dir.is_dir():
            _logger.warning("未找到 TTS 模型目录，语音播报不可用: %s", model_dir)
            return
        if not str(model_dir).isascii():
            _logger.warning(
                "TTS 模型目录必须为纯 ASCII 路径（sherpa-onnx/kaldifst 限制）: %s",
                model_dir,
            )
            return
        required = [
            model_dir / self.MODEL_FILE,
            model_dir / "lexicon.txt",
            model_dir / "tokens.txt",
            model_dir / "dict",
            *[model_dir / name for name in self.RULE_FSTS],
        ]
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            _logger.warning("TTS 模型文件缺失，语音播报不可用: %s", ", ".join(missing))
            return
        self._available = True

    @property
    def is_available(self) -> bool:
        """模型文件齐全且可加载时为 ``True``。"""
        return self._available

    @property
    def model_dir(self) -> Path:
        """模型目录。"""
        return self._model_dir

    @property
    def cache_dir(self) -> Path:
        """缓存目录。"""
        return self._cache_dir

    def load(self) -> bool:
        """懒加载 sherpa-onnx 引擎（线程安全，只加载一次）。

        Returns:
            加载成功返回 ``True``；模型不可用或加载失败返回 ``False``。
        """
        with self._lock:
            if self._tts is not None:
                return True
            if not self._available:
                return False
            model_dir = self._model_dir
            try:
                config = sherpa_onnx.OfflineTtsConfig(
                    model=sherpa_onnx.OfflineTtsModelConfig(
                        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                            model=str(model_dir / self.MODEL_FILE),
                            lexicon=str(model_dir / "lexicon.txt"),
                            tokens=str(model_dir / "tokens.txt"),
                            dict_dir=str(model_dir / "dict"),
                        ),
                        num_threads=2,
                        provider="cpu",
                        debug=False,
                    ),
                    rule_fsts=",".join(
                        str(model_dir / name) for name in self.RULE_FSTS
                    ),
                    max_num_sentences=1,
                )
                self._tts = sherpa_onnx.OfflineTts(config)
            except Exception as error:  # 模型加载失败时安全降级
                _logger.warning("加载 TTS 模型失败，语音播报不可用: %s", error)
                self._available = False
                return False
            return True

    def cache_key(self, text: str) -> str:
        """生成文本对应的缓存键（包含引擎版本、发音人与语速）。"""
        payload = f"{self.ENGINE_VERSION}|{self.SID}|{self.SPEED}|{text}"
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

    def cache_path(self, text: str) -> Path:
        """返回文本对应的缓存 WAV 路径（不保证文件存在）。"""
        return self._cache_dir / f"{self.cache_key(text)}.wav"

    def ensure_cached(self, text: str) -> Path | None:
        """若文本已有缓存 WAV 则返回路径，否则返回 ``None``。"""
        path = self.cache_path(text)
        if path.exists() and path.stat().st_size > 0:
            try:
                os.utime(path, None)
            except OSError:
                pass
            return path
        return None

    def _trim_silence(self, audio: np.ndarray, sample_rate: int) -> np.ndarray:
        indices = np.where(np.abs(audio) > self.TRIM_THRESHOLD)[0]
        if len(indices) == 0:
            return audio
        first = max(0, int(indices[0]) - int(sample_rate * self.LEAD_PAD_SEC))
        last = min(len(audio), int(indices[-1]) + int(sample_rate * self.TAIL_PAD_SEC))
        return audio[first:last].copy()

    def _postprocess(self, audio: np.ndarray, sample_rate: int) -> np.ndarray:
        processed = self._trim_silence(audio.astype(np.float64), sample_rate)
        if len(processed) == 0:
            return processed
        rms = float(np.sqrt(np.mean(processed * processed)))
        peak = float(np.max(np.abs(processed)))
        if rms > 1e-9 and peak > 1e-9:
            scale = min(self.TARGET_RMS / rms, self.PEAK_LIMIT / peak)
            processed *= scale
        peak = float(np.max(np.abs(processed)))
        if peak > self.PEAK_LIMIT:
            processed *= self.PEAK_LIMIT / peak
        fade = max(1, int(sample_rate * self.EDGE_FADE_SEC))
        if len(processed) > 2 * fade:
            processed[:fade] *= np.linspace(0.0, 1.0, fade)
            processed[-fade:] *= np.linspace(1.0, 0.0, fade)
        return processed

    def _write_wav(self, path: Path, samples: np.ndarray, sample_rate: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(".tmp")
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(str(temp_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm.tobytes())
        os.replace(temp_path, path)

    def synthesize_to_wav(self, text: str) -> Path | None:
        """合成整句并返回 WAV 路径（优先命中缓存）。

        Args:
            text: 要朗读的完整中文句子。

        Returns:
            WAV 文件路径；文本为空、模型不可用或合成失败时返回 ``None``。
        """
        text = text.strip()
        if not text:
            return None
        cached = self.ensure_cached(text)
        if cached is not None:
            return cached
        if not self.load():
            return None
        with self._lock:
            if self._tts is None:
                return None
            try:
                generated = self._tts.generate(
                    text, sid=self.SID, speed=self.SPEED
                )
                samples = np.asarray(generated.samples, dtype=np.float64)
                sample_rate = int(generated.sample_rate)
            except Exception as error:  # 合成异常降级为静音
                _logger.warning("语音合成失败(%s): %s", text, error)
                return None
        if samples.size == 0 or sample_rate <= 0:
            _logger.warning("语音合成结果为空: %s", text)
            return None
        processed = self._postprocess(samples, sample_rate)
        if processed.size == 0:
            _logger.warning("语音后处理结果为空: %s", text)
            return None
        path = self.cache_path(text)
        try:
            self._write_wav(path, processed, sample_rate)
            self._prune_cache()
        except (OSError, wave.Error) as error:
            _logger.warning("写入语音缓存失败: %s", error)
            return None
        return path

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
