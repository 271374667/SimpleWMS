"""开发期语音片段生成脚本：调用 piper 预渲染中文语音片段并写入 assets/voices。

运行示例：
    uv run python scripts/render_voice_assets.py

运行时程序不加载 piper 模型，只读取本脚本生成的片段 WAV 与 manifest.json；
因此修改了片段文案或音色后才需要重新运行本脚本。
"""

from __future__ import annotations

import argparse
import json
import logging
import wave
from pathlib import Path

import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = ROOT_DIR / "assets" / "voices"
DEFAULT_VERSION = "2026-12-19"
MODEL_CANDIDATES = (
    ROOT_DIR / "data" / "models" / "piper" / "zh_CN-huayan-x_low.onnx",
    ROOT_DIR / "自我小测试" / "zh_CN-huayan-x_low.onnx",
)

TARGET_RMS = 0.17
PEAK_LIMIT = 0.95
TRIM_THRESHOLD = 0.012
LEAD_PAD_SEC = 0.006
TAIL_PAD_SEC = 0.020
EDGE_FADE_SEC = 0.003


class RenderVoiceAssets:
    """将预定义文案渲染为语音片段 WAV 与 manifest.json 的渲染器。"""

    FRAGMENTS: dict[str, str] = {
        **{f"NUM_{i}": text for i, text in enumerate("零一二三四五六七八九")},
        "NUM_10": "十",
        **{
            f"NUM_TENS_{i}": f"{text}十"
            for i, text in enumerate("零一二三四五六七八九")
            if i >= 1
        },
        **{
            f"NUM_HUNDREDS_{i}": f"{text}百"
            for i, text in enumerate("零一二三四五六七八九")
            if i >= 1
        },
        **{
            f"NUM_THOUSANDS_{i}": f"{text}千"
            for i, text in enumerate("零一二三四五六七八九")
            if i >= 1
        },
        "WORD_GONG": "共",
        "WORD_JIAN": "件",
        "WORD_DI": "第",
        "WORD_BO": "波",
        "WORD_PI": "批",
        "TPL_RETRIEVAL_OK": "出库成功，共",
        "TPL_STORAGE_OK": "入库成功，共",
        "TPL_RETURN_OK": "退货成功，共",
        "TPL_ADDED": "已添加",
        "TPL_CONFIRM_OUT": "确认出库吗",
        "TPL_CONFIRM_IN": "确认入库吗",
        "TPL_CONFIRM_RETURN": "确认退货吗",
        "TPL_MULTI_WAVES": "多个波次",
        "TPL_MULTI_BATCHES": "多个批次",
        "SYS_RETURN_ON": "已进入退货模式",
        "SYS_RETURN_OFF": "已退出退货模式",
        "SYS_NO_DATA": "没有数据",
        "SYS_CLEARED": "已清空",
        "SYS_VOICE_ON": "语音播报已开启",
        "ERR_BARCODE": "条码无效",
        "ERR_DUP": "重复添加",
        "ERR_NOT_FOUND": "商品不存在",
        "ERR_SOLD": "商品已出库",
        "ERR_NOT_RETURNABLE": "不可退货",
        "ERR_RETURN_MODE_FIRST": "请先开启退货模式",
        "ERR_NEED_NAME": "请填写名称",
        "ERR_NEED_BRAND": "请填写品牌",
        "ERR_NEED_PRICE": "请填写价格",
        "ERR_BATCH_TOO_BIG": "批次过大",
        "ERR_BATCH_LIMIT": "批次已达上限",
        "ERR_EXIT_RETURN_MODE": "退出退货模式",
        "ERR_STORAGE_FAIL": "入库失败",
        "ERR_RETRIEVAL_FAIL": "出库失败",
        "ERR_RETURN_FAIL": "退货失败",
    }

    def __init__(self, model_path: Path, output_dir: Path, version: str) -> None:
        self._model_path = model_path
        self._output_dir = output_dir
        self._version = version

    @staticmethod
    def resolve_model_path(explicit: str | None) -> Path:
        """按命令行参数或候选路径解析 piper 模型位置。"""
        if explicit:
            return Path(explicit).expanduser().resolve()
        for candidate in MODEL_CANDIDATES:
            if candidate.exists():
                return candidate
        return MODEL_CANDIDATES[0]

    def _trim_silence(self, audio: np.ndarray, sample_rate: int) -> np.ndarray:
        indices = np.where(np.abs(audio) > TRIM_THRESHOLD)[0]
        if len(indices) == 0:
            return audio
        first = max(0, int(indices[0]) - int(sample_rate * LEAD_PAD_SEC))
        last = min(
            len(audio), int(indices[-1]) + int(sample_rate * TAIL_PAD_SEC)
        )
        return audio[first:last].copy()

    def _postprocess(self, audio: np.ndarray, sample_rate: int) -> np.ndarray:
        processed = self._trim_silence(audio.astype(np.float64), sample_rate)
        if len(processed) == 0:
            return processed
        rms = float(np.sqrt(np.mean(processed * processed)))
        peak = float(np.max(np.abs(processed)))
        if rms > 1e-9 and peak > 1e-9:
            scale = min(TARGET_RMS / rms, PEAK_LIMIT / peak)
            processed *= scale
        peak = float(np.max(np.abs(processed)))
        if peak > PEAK_LIMIT:
            processed *= PEAK_LIMIT / peak
        fade = max(1, int(sample_rate * EDGE_FADE_SEC))
        if len(processed) > 2 * fade:
            processed[:fade] *= np.linspace(0.0, 1.0, fade)
            processed[-fade:] *= np.linspace(1.0, 0.0, fade)
        return processed

    @staticmethod
    def _write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm.tobytes())

    def render(self) -> None:
        """渲染全部片段并写出清单。"""
        logging.getLogger("piper_tts").setLevel(logging.ERROR)
        from piper_tts import PiperVoice, SynthesisConfig

        if not self._model_path.exists():
            raise FileNotFoundError(
                f"未找到 piper 模型: {self._model_path}；"
                "请通过 --model 指定 zh_CN-huayan-x_low.onnx 路径"
            )
        voice = PiperVoice.load(self._model_path)
        sample_rate = voice.config.sample_rate
        self._output_dir.mkdir(parents=True, exist_ok=True)
        manifest_fragments: dict[str, dict[str, object]] = {}
        for key, text in self.FRAGMENTS.items():
            chunks = list(voice.synthesize(text, syn_config=SynthesisConfig()))
            if not chunks:
                raise RuntimeError(f"合成失败（空音频）: {key} {text!r}")
            audio = np.concatenate(
                [chunk.audio_float_array for chunk in chunks]
            ).astype(np.float64)
            raw_duration = len(audio) / sample_rate
            processed = self._postprocess(audio, sample_rate)
            if len(processed) == 0:
                raise RuntimeError(f"处理失败（空音频）: {key} {text!r}")
            file_name = f"{key}.wav"
            self._write_wav(self._output_dir / file_name, processed, sample_rate)
            manifest_fragments[key] = {
                "text": text,
                "file": file_name,
                "duration": round(len(processed) / sample_rate, 4),
                "raw_duration": round(raw_duration, 4),
                "peak": round(float(np.max(np.abs(processed))), 4),
                "rms": round(float(np.sqrt(np.mean(processed * processed))), 4),
                "sample_rate": sample_rate,
            }
        manifest = {
            "version": self._version,
            "format": {
                "sample_rate": sample_rate,
                "sample_width": 2,
                "channels": 1,
            },
            "fragments": manifest_fragments,
        }
        (self._output_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"已生成 {len(manifest_fragments)} 个语音片段到 {self._output_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 SimpleWMS 语音片段资源")
    parser.add_argument("--model", default=None, help="piper 模型 .onnx 路径")
    parser.add_argument(
        "--output", default=str(DEFAULT_OUTPUT_DIR), help="输出目录（默认 assets/voices）"
    )
    parser.add_argument("--version", default=DEFAULT_VERSION, help="音库版本号")
    args = parser.parse_args()
    model_path = RenderVoiceAssets.resolve_model_path(args.model)
    renderer = RenderVoiceAssets(model_path, Path(args.output), args.version)
    renderer.render()


if __name__ == "__main__":
    main()
