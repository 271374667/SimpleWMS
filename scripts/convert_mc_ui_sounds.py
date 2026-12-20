"""从本地 Minecraft assets 索引提取并转换界面音效为统一 WAV。

默认源：G:/Game/Minecraft/.minecraft/assets/indexes/32.json + objects/<hash前两位>/<hash>
默认输出：assets/sounds/mc_*.wav（48kHz 单声道 16-bit）
说明：仅替换界面交互音效；错误音（low_power_warning）与正确音（glass_success/glass_scan_success）保持不变。
可按需传 --mc-dir / --index / --output 指定路径。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

DEFAULT_MC_DIR = Path(r"G:\Game\Minecraft\.minecraft")
DEFAULT_INDEX = "32.json"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "assets" / "sounds"

# 枚举键 -> (Minecraft 资源路径, 输出文件名, 中文说明)
MAPPING: dict[str, tuple[str, str, str]] = {
    "CLICK": ("random/click.ogg", "mc_click.wav", "普通按钮点击（经典石质点击）"),
    "CARD_CLICK": ("random/orb.ogg", "mc_card_click.wav", "主页卡片点击（经验球提示音）"),
    "ROW_SELECT": ("block/chiseled_bookshelf/pickup1.ogg", "mc_row_select.wav", "表格行/单元格选中（书架拾取，轻柔）"),
    "HEADER_RESIZE": ("note/bd.ogg", "mc_header_resize.wav", "表头列宽拉伸（低音鼓轻点，低沉柔和）"),
    "INPUT_FOCUS": ("ui/loom/select_pattern1.ogg", "mc_input_focus.wav", "输入框/数字框获得焦点（织布机选择图案，轻柔）"),
    "SPIN_STEP": ("note/cow_bell.ogg", "mc_spin_step.wav", "数字框步进按钮/滚轮（牛铃声）"),
    "SIDEBAR_OPEN": ("ui/toast/in.ogg", "mc_sidebar_open.wav", "侧边栏展开（Toast 滑入）"),
    "SIDEBAR_CLOSE": ("ui/toast/out.ogg", "mc_sidebar_close.wav", "侧边栏收起（Toast 滑出）"),
    "NAV": ("item/book/open_flip1.ogg", "mc_nav.wav", "导航/页面切换（翻书页）"),
    "EXPAND_ON": ("block/chest/open.ogg", "mc_expand_on.wav", "展开卡片/面板（打开箱子）"),
    "EXPAND_OFF": ("block/chest/close1.ogg", "mc_expand_off.wav", "收起卡片/面板（关闭箱子）"),
    "COMBO_OPEN": ("random/wood_click.ogg", "mc_combo_open.wav", "ComboBox 拉开（木质点击）"),
    "OPTION_SELECT": ("random/pop.ogg", "mc_option_select.wav", "下拉/菜单选项选中（泡泡音）"),
    "SLIDER_GRAB": ("block/cherrywood_button/cherrywood_click.ogg", "mc_slider_grab.wav", "滑块按下（樱桃木按钮）"),
    "SLIDER_TICK": ("note/hat.ogg", "mc_slider_tick.wav", "滑块拖动（音符盒 hat 轻点）"),
    "SLIDER_RELEASE": ("note/xylobone.ogg", "mc_slider_release.wav", "滑块松开（木琴短音）"),
    "SWITCH_ON": ("note/pling.ogg", "mc_switch_on.wav", "开关打开（音符盒 pling）"),
    "SWITCH_OFF": ("note/bell.ogg", "mc_switch_off.wav", "开关关闭（音符盒 bell）"),
    "CHECK_ON": ("block/amethyst/place1.ogg", "mc_check_on.wav", "复选框勾选（紫水晶放置 1）"),
    "CHECK_OFF": ("block/amethyst/place2.ogg", "mc_check_off.wav", "复选框取消（紫水晶放置 2）"),
    "MENU_OPEN": ("item/book/open_flip3.ogg", "mc_menu_open.wav", "菜单展开（翻书页 3）"),
    "QUESTION": ("note/harp.ogg", "mc_question.wav", "对话框弹出（竖琴短音）"),
    "SWITCH": ("note/guitar.ogg", "mc_switch.wav", "退货模式切换（吉他）"),
    "DROP": ("item/book/close_put1.ogg", "mc_drop.wav", "删除当前行（合书轻放）"),
    "CLEAR": ("block/chest/close2.ogg", "mc_clear.wav", "清空表格（关闭箱子 2）"),
    "SCAN_SUCCESS": ("note/iron_xylophone.ogg", "mc_scan_success.wav", "逐件扫码成功（铁木琴短音）"),
    "SCAN_ERROR": ("mob/villager/no2.ogg", "mc_error.wav", "逐件扫码失败（村民摇头 no，明显失败提示）"),
    "SUCCESS": ("random/levelup.ogg", "mc_success.wav", "入库/出库/退货提交成功（升级音）"),
    "ERROR": ("mob/villager/no2.ogg", "mc_error.wav", "通用失败（同 SCAN_ERROR）"),
}

TARGET_PEAK = 0.88
PEAK_OVERRIDES: dict[str, float] = {
    "ROW_SELECT": 0.70,
    "HEADER_RESIZE": 0.45,
    "INPUT_FOCUS": 0.55,
    "SCAN_ERROR": 0.88,
    "ERROR": 0.88,
}
EDGE_FADE_SEC = 0.003
LEAD_PAD_SEC = 0.008
TAIL_PAD_SEC = 0.060


def _source_file(
    relative_name: str, objects: dict[str, dict[str, str]], mc_dir: Path
) -> Path:
    key = f"minecraft/sounds/{relative_name}"
    if key not in objects:
        raise KeyError(f"索引中不存在音效: {key}")
    digest = objects[key]["hash"]
    return mc_dir / "assets" / "objects" / digest[:2] / digest


def _decode_mono_48k(path: Path) -> np.ndarray:
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            "48000",
            "-f",
            "f32le",
            "-",
        ],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(result.stdout, dtype="<f4").astype(np.float64)


def _process(
    audio: np.ndarray, sample_rate: int = 48000, target_peak: float = TARGET_PEAK
) -> np.ndarray:
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak <= 1e-9:
        return audio
    threshold = max(0.004, peak * 0.02)
    active = np.where(np.abs(audio) > threshold)[0]
    if len(active) == 0:
        return audio
    start = max(0, int(active[0]) - int(sample_rate * LEAD_PAD_SEC))
    end = min(len(audio), int(active[-1]) + int(sample_rate * TAIL_PAD_SEC))
    processed = audio[start:end].copy()
    peak = float(np.max(np.abs(processed)))
    if peak > 1e-9:
        processed *= target_peak / peak
    fade = max(1, int(sample_rate * EDGE_FADE_SEC))
    if len(processed) > 2 * fade:
        processed[:fade] *= np.linspace(0.0, 1.0, fade)
        processed[-fade:] *= np.linspace(1.0, 0.0, fade)
    peak = float(np.max(np.abs(processed)))
    if peak > 1e-9:
        processed *= target_peak / peak
    return processed


def _write_wav(path: Path, samples: np.ndarray, sample_rate: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def main() -> None:
    parser = argparse.ArgumentParser(description="将 Minecraft 界面音效转换为项目 WAV 资源")
    parser.add_argument("--mc-dir", default=str(DEFAULT_MC_DIR), help=".minecraft 目录")
    parser.add_argument("--index", default=DEFAULT_INDEX, help="assets/indexes 下的索引文件名")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="输出目录")
    args = parser.parse_args()
    mc_dir = Path(args.mc_dir)
    index_path = mc_dir / "assets" / "indexes" / args.index
    output_dir = Path(args.output)
    objects = json.loads(index_path.read_text(encoding="utf-8"))["objects"]
    output_dir.mkdir(parents=True, exist_ok=True)
    for key, (mc_relative, output_name, _desc) in MAPPING.items():
        source = _source_file(mc_relative, objects, mc_dir)
        audio = _process(
            _decode_mono_48k(source),
            target_peak=PEAK_OVERRIDES.get(key, TARGET_PEAK),
        )
        _write_wav(output_dir / output_name, audio)
        print(
            f"{key:14s} {output_name:22s} {len(audio) / 48000.0:.3f}s "
            f"peak={float(np.max(np.abs(audio))):.2f} <- {mc_relative}"
        )


if __name__ == "__main__":
    main()
