"""开发期语音片段生成脚本：调用 sherpa-onnx（vits-zh-hf-fanchen-C）预渲染中文语音片段。

运行示例：
    uv run python scripts/render_voice_assets.py

运行时程序不加载 TTS 模型，只读取本脚本生成的片段 WAV 与 manifest.json；
因此修改了片段文案或音色后才需要重新运行本脚本。

Note:
    模型目录必须位于纯 ASCII 路径下，sherpa-onnx 底层 kaldifst 读取 rule_fsts 时
    遇到中文路径会报错。
"""

from __future__ import annotations

import argparse
import json
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = ROOT_DIR / "assets" / "voices"
DEFAULT_VERSION = "2026-12-19-fanchen"
DEFAULT_MODEL_DIR = ROOT_DIR / "data" / "models" / "vits-zh-hf-fanchen-C"
RULE_FSTS = ("date.fst", "number.fst", "phone.fst", "new_heteronym.fst")
SID = 0
SPEED = 1.0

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

    def __init__(self, model_dir: Path, output_dir: Path, version: str) -> None:
        self._model_dir = model_dir
        self._output_dir = output_dir
        self._version = version

    @staticmethod
    def resolve_model_dir(explicit: str | None) -> Path:
        """按命令行参数解析 sherpa-onnx 模型目录（允许传入 .onnx 或目录路径）。"""
        if explicit:
            path = Path(explicit).expanduser().resolve()
            return path.parent if path.is_file() else path
        return DEFAULT_MODEL_DIR

    def _create_tts(self) -> "sherpa_onnx.OfflineTts":
        model_dir = self._model_dir
        if not model_dir.is_dir():
            raise FileNotFoundError(
                f"未找到 TTS 模型目录: {model_dir}；请下载解压 "
                "vits-zh-hf-fanchen-C 后通过 --model 指定目录"
            )
        if not str(model_dir).isascii():
            raise ValueError(
                f"模型目录必须为纯 ASCII 路径（sherpa-onnx/kaldifst 限制）: {model_dir}"
            )
        required = [
            model_dir / "vits-zh-hf-fanchen-C.onnx",
            model_dir / "lexicon.txt",
            model_dir / "tokens.txt",
            model_dir / "dict",
            *[model_dir / name for name in RULE_FSTS],
        ]
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            raise FileNotFoundError(f"模型目录缺少必要文件: {', '.join(missing)}")
        config = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=str(model_dir / "vits-zh-hf-fanchen-C.onnx"),
                    lexicon=str(model_dir / "lexicon.txt"),
                    tokens=str(model_dir / "tokens.txt"),
                    dict_dir=str(model_dir / "dict"),
                ),
                num_threads=2,
                provider="cpu",
                debug=False,
            ),
            rule_fsts=",".join(str(model_dir / name) for name in RULE_FSTS),
            max_num_sentences=1,
        )
        return sherpa_onnx.OfflineTts(config)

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
        tts = self._create_tts()
        sample_rate = int(tts.sample_rate)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        manifest_fragments: dict[str, dict[str, object]] = {}
        for key, text in self.FRAGMENTS.items():
            generated = tts.generate(text, sid=SID, speed=SPEED)
            audio = np.asarray(generated.samples, dtype=np.float64)
            if audio.size == 0:
                raise RuntimeError(f"合成失败（空音频）: {key} {text!r}")
            audio_sample_rate = int(generated.sample_rate)
            if audio_sample_rate != sample_rate:
                raise RuntimeError(
                    f"片段采样率不一致: {audio_sample_rate} != {sample_rate}"
                )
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
    parser.add_argument(
        "--model", default=None, help="sherpa-onnx 模型目录（默认 data/models/vits-zh-hf-fanchen-C）"
    )
    parser.add_argument(
        "--output", default=str(DEFAULT_OUTPUT_DIR), help="输出目录（默认 assets/voices）"
    )
    parser.add_argument("--version", default=DEFAULT_VERSION, help="音库版本号")
    args = parser.parse_args()
    model_dir = RenderVoiceAssets.resolve_model_dir(args.model)
    renderer = RenderVoiceAssets(model_dir, Path(args.output), args.version)
    renderer.render()


if __name__ == "__main__":
    main()
