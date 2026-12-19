"""音频基础模块测试：整句文案拼装、TTS 引擎缓存/后处理、音效资源与播放器队列。"""

from __future__ import annotations

import wave
from collections import deque
from pathlib import Path

import numpy as np
import pytest

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer
from src.common.audio.speech_text import SpeechText
from src.common.audio.tts_engine import TtsEngine
from src.core.constant import SOUND_DIR, TTS_MODEL_DIR


class TestSpeechTextNumbers:
    @pytest.mark.parametrize(
        ("number", "expected"),
        [
            (0, "零"),
            (1, "一"),
            (10, "十"),
            (11, "十一"),
            (12, "十二"),
            (20, "二十"),
            (21, "二十一"),
            (101, "一百零一"),
            (105, "一百零五"),
            (110, "一百一十"),
            (111, "一百一十一"),
            (1000, "一千"),
            (1001, "一千零一"),
            (1010, "一千零一十"),
            (1100, "一千一百"),
            (9999, "九千九百九十九"),
        ],
    )
    def test_number_text(self, number: int, expected: str):
        assert SpeechText.number_text(number) == expected

    @pytest.mark.parametrize("number", [-1, 10000])
    def test_number_text_out_of_range(self, number: int):
        with pytest.raises(ValueError):
            SpeechText.number_text(number)


class TestSpeechTextPhrases:
    def test_confirm_single_and_multi_wave(self):
        assert (
            SpeechText.outbound_confirm(105, [7])
            == "共一百零五件，第七波，确认出库吗"
        )
        assert (
            SpeechText.outbound_confirm(3, [2, 5])
            == "共三件，多个波次，确认出库吗"
        )
        assert (
            SpeechText.outbound_confirm(3, [2, 2])
            == "共三件，第二波，确认出库吗"
        )
        assert SpeechText.outbound_confirm(2, []) == "共二件，确认出库吗"

    def test_success_storage_return_phrases(self):
        assert SpeechText.outbound_success(12) == "出库成功，共十二件"
        assert SpeechText.storage_added(3, [1]) == "已添加三件，第一批"
        assert SpeechText.storage_added(20, [1, 2]) == "已添加二十件，多个批次"
        assert (
            SpeechText.storage_confirm(2, [1, 2])
            == "共二件，多个批次，确认入库吗"
        )
        assert SpeechText.storage_confirm(5, [3]) == "共五件，第三批，确认入库吗"
        assert SpeechText.storage_success(1) == "入库成功，共一件"
        assert SpeechText.return_confirm(5) == "共五件，确认退货吗"
        assert SpeechText.return_success(5) == "退货成功，共五件"
        assert SpeechText.ERR_SOLD == "商品已出库"
        assert SpeechText.SYS_NO_DATA == "没有数据"


@pytest.mark.skipif(
    not SOUND_DIR.is_dir(), reason="音效资源为本地生成，不入 Git 追踪"
)
class TestSoundAssets:
    def test_sound_assets_exist_and_format(self):
        expected_files = {effect.value for effect in SoundEffect}
        for file_name in expected_files:
            path = SOUND_DIR / file_name
            assert path.exists(), path
            with wave.open(str(path), "rb") as wf:
                assert wf.getframerate() == 48000
                assert wf.getsampwidth() == 2
                assert wf.getnchannels() == 1
                assert wf.getnframes() > 0


class TestTtsEngine:
    def test_missing_model_unavailable(self, tmp_path: Path):
        engine = TtsEngine(tmp_path / "missing", tmp_path / "cache")
        assert engine.is_available is False
        assert engine.synthesize_to_wav("没有数据") is None

    def test_non_ascii_model_dir_unavailable(self, tmp_path: Path):
        model_dir = tmp_path / "中文模型"
        model_dir.mkdir()
        for name in (
            "vits-zh-hf-fanchen-C.onnx",
            "lexicon.txt",
            "tokens.txt",
            "date.fst",
            "number.fst",
            "phone.fst",
            "new_heteronym.fst",
        ):
            (model_dir / name).write_bytes(b"x")
        (model_dir / "dict").mkdir()
        engine = TtsEngine(model_dir, tmp_path / "cache")
        assert engine.is_available is False

    def test_cache_path_and_ensure_cached(self, tmp_path: Path):
        engine = TtsEngine(tmp_path / "missing", tmp_path / "cache")
        path = engine.cache_path("没有数据")
        assert path != engine.cache_path("已进入退货模式")
        assert engine.ensure_cached("没有数据") is None
        path.parent.mkdir(parents=True)
        path.write_bytes(b"RIFF")
        assert engine.ensure_cached("没有数据") == path

    def test_postprocess_trims_and_normalizes(self):
        engine = TtsEngine(TTS_MODEL_DIR, Path("unused"))
        sample_rate = 16000
        tone = 0.05 * np.sin(
            2.0 * np.pi * 440.0 * np.arange(sample_rate // 2) / sample_rate
        )
        audio = np.concatenate(
            [np.zeros(sample_rate // 5), tone, np.zeros(sample_rate // 5)]
        )
        processed = engine._postprocess(audio, sample_rate)
        assert len(processed) < len(audio)
        assert float(np.max(np.abs(processed))) <= 0.9501
        assert float(np.sqrt(np.mean(processed * processed))) == pytest.approx(
            TtsEngine.TARGET_RMS, rel=0.2
        )


class _FakeScanPlayer:
    def __init__(self) -> None:
        self.playing = False
        self.play_count = 0
        self.volume = 0.0

    def isPlaying(self) -> bool:
        return self.playing

    def stop(self) -> None:
        self.playing = False

    def setVolume(self, volume: float) -> None:
        self.volume = volume

    def play(self) -> None:
        self.playing = True
        self.play_count += 1


class TestSoundPlayerQueue:
    def _make_player(self, pool_size: int, queue_limit: int) -> SoundPlayer:
        player = SoundPlayer.__new__(SoundPlayer)
        player._sound_dir = SOUND_DIR
        player._effect_players = {}
        player._scan_success_pool = [_FakeScanPlayer() for _ in range(pool_size)]
        player._scan_error_pool = [_FakeScanPlayer() for _ in range(pool_size)]
        player._pending_scan = deque()
        player._voice_player = _FakeScanPlayer()
        player._available = True
        player.SCAN_QUEUE_LIMIT = queue_limit
        return player

    def test_each_scan_result_enqueued(self):
        player = self._make_player(1, 8)
        player.enqueue_scan_result(True, 70)
        player.enqueue_scan_result(True, 70)
        assert player._scan_success_pool[0].play_count == 1
        assert len(player._pending_scan) == 1
        player._scan_success_pool[0].playing = False
        player._on_scan_player_playing_changed()
        assert player._scan_success_pool[0].play_count == 2
        assert len(player._pending_scan) == 0

    def test_queue_overflow_keeps_error(self):
        player = self._make_player(1, 2)
        player.enqueue_scan_result(True, 70)
        player.enqueue_scan_result(True, 70)
        player.enqueue_scan_result(True, 70)
        player.enqueue_scan_result(True, 70)
        assert len(player._pending_scan) == 2
        player._scan_error_pool[0].playing = True
        player.enqueue_scan_result(False, 70)
        assert len(player._pending_scan) == 2
        assert any(is_success is False for is_success, _ in player._pending_scan)
