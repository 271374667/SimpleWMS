"""音频基础模块测试：文案片段拼装、片段清单/拼接、音效资源与播放器队列。"""

from __future__ import annotations

import wave
from collections import deque
from pathlib import Path

import pytest

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer
from src.common.audio.speech_text import SpeechText
from src.common.audio.voice_assembler import VoiceAssembler
from src.common.audio.voice_manifest import VoiceManifest
from src.core.constant import SOUND_DIR, VOICE_DIR


class TestSpeechTextNumbers:
    @pytest.mark.parametrize(
        ("number", "expected"),
        [
            (0, ["NUM_0"]),
            (1, ["NUM_1"]),
            (10, ["NUM_10"]),
            (11, ["NUM_10", "NUM_1"]),
            (12, ["NUM_10", "NUM_2"]),
            (20, ["NUM_TENS_2"]),
            (21, ["NUM_TENS_2", "NUM_1"]),
            (101, ["NUM_HUNDREDS_1", "NUM_0", "NUM_1"]),
            (105, ["NUM_HUNDREDS_1", "NUM_0", "NUM_5"]),
            (110, ["NUM_HUNDREDS_1", "NUM_TENS_1"]),
            (111, ["NUM_HUNDREDS_1", "NUM_TENS_1", "NUM_1"]),
            (1000, ["NUM_THOUSANDS_1"]),
            (1001, ["NUM_THOUSANDS_1", "NUM_0", "NUM_1"]),
            (1010, ["NUM_THOUSANDS_1", "NUM_0", "NUM_TENS_1"]),
            (1100, ["NUM_THOUSANDS_1", "NUM_HUNDREDS_1"]),
            (9999, ["NUM_THOUSANDS_9", "NUM_HUNDREDS_9", "NUM_TENS_9", "NUM_9"]),
        ],
    )
    def test_number_segments(self, number: int, expected: list[str]):
        assert SpeechText.number_segments(number) == expected

    @pytest.mark.parametrize("number", [-1, 10000])
    def test_number_segments_out_of_range(self, number: int):
        with pytest.raises(ValueError):
            SpeechText.number_segments(number)


class TestSpeechTextPhrases:
    def test_confirm_single_and_multi_wave(self):
        assert SpeechText.outbound_confirm(105, [7]) == [
            "WORD_GONG",
            "NUM_HUNDREDS_1",
            "NUM_0",
            "NUM_5",
            "WORD_JIAN",
            "WORD_DI",
            "NUM_7",
            "WORD_BO",
            "TPL_CONFIRM_OUT",
        ]
        assert SpeechText.outbound_confirm(3, [2, 5]) == [
            "WORD_GONG",
            "NUM_3",
            "WORD_JIAN",
            "TPL_MULTI_WAVES",
            "TPL_CONFIRM_OUT",
        ]
        assert SpeechText.outbound_confirm(3, [2, 2]) == [
            "WORD_GONG",
            "NUM_3",
            "WORD_JIAN",
            "WORD_DI",
            "NUM_2",
            "WORD_BO",
            "TPL_CONFIRM_OUT",
        ]

    def test_success_storage_return_phrases(self):
        assert SpeechText.outbound_success(12) == [
            "TPL_RETRIEVAL_OK",
            "NUM_10",
            "NUM_2",
            "WORD_JIAN",
        ]
        assert SpeechText.storage_added(20, [3]) == [
            "TPL_ADDED",
            "NUM_TENS_2",
            "WORD_JIAN",
            "WORD_DI",
            "NUM_3",
            "WORD_PI",
        ]
        assert SpeechText.storage_confirm(2, [1, 2]) == [
            "WORD_GONG",
            "NUM_2",
            "WORD_JIAN",
            "TPL_MULTI_BATCHES",
            "TPL_CONFIRM_IN",
        ]
        assert SpeechText.storage_success(1) == [
            "TPL_STORAGE_OK",
            "NUM_1",
            "WORD_JIAN",
        ]
        assert SpeechText.return_confirm(5) == [
            "WORD_GONG",
            "NUM_5",
            "WORD_JIAN",
            "TPL_CONFIRM_RETURN",
        ]
        assert SpeechText.return_success(5) == [
            "TPL_RETURN_OK",
            "NUM_5",
            "WORD_JIAN",
        ]
        assert SpeechText.fixed(SpeechText.ERR_SOLD) == ["ERR_SOLD"]


class TestVoiceAssets:
    def test_manifest_covers_all_required_keys(self):
        manifest = VoiceManifest.load(VOICE_DIR)
        assert manifest is not None
        required = {
            "SYS_RETURN_ON",
            "SYS_RETURN_OFF",
            "SYS_NO_DATA",
            "SYS_CLEARED",
            "SYS_VOICE_ON",
            "TPL_RETRIEVAL_OK",
            "TPL_STORAGE_OK",
            "TPL_RETURN_OK",
            "TPL_ADDED",
            "TPL_CONFIRM_OUT",
            "TPL_CONFIRM_IN",
            "TPL_CONFIRM_RETURN",
            "TPL_MULTI_WAVES",
            "TPL_MULTI_BATCHES",
            "WORD_GONG",
            "WORD_JIAN",
            "WORD_DI",
            "WORD_BO",
            "WORD_PI",
            "ERR_BARCODE",
            "ERR_DUP",
            "ERR_NOT_FOUND",
            "ERR_SOLD",
            "ERR_NOT_RETURNABLE",
            "ERR_RETURN_MODE_FIRST",
            "ERR_NEED_NAME",
            "ERR_NEED_BRAND",
            "ERR_NEED_PRICE",
            "ERR_BATCH_TOO_BIG",
            "ERR_BATCH_LIMIT",
            "ERR_EXIT_RETURN_MODE",
            "ERR_STORAGE_FAIL",
            "ERR_RETRIEVAL_FAIL",
            "ERR_RETURN_FAIL",
            *{f"NUM_{i}" for i in range(10)},
            "NUM_10",
            *{f"NUM_TENS_{i}" for i in range(1, 10)},
            *{f"NUM_HUNDREDS_{i}" for i in range(1, 10)},
            *{f"NUM_THOUSANDS_{i}" for i in range(1, 10)},
        }
        missing = sorted(required - set(manifest.fragments))
        assert missing == []
        for key in required:
            fragment = manifest.fragments[key]
            assert (VOICE_DIR / fragment.file).exists()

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

    def test_voice_fragments_format_and_peak(self):
        manifest = VoiceManifest.load(VOICE_DIR)
        assert manifest is not None
        for fragment in manifest.fragments.values():
            with wave.open(str(VOICE_DIR / fragment.file), "rb") as wf:
                assert wf.getframerate() == manifest.sample_rate
                assert wf.getsampwidth() == manifest.sample_width
                assert wf.getnchannels() == manifest.channels
                assert wf.getnframes() > 0


class TestVoiceAssembler:
    def test_assemble_and_cache(self, tmp_path: Path):
        assembler = VoiceAssembler(VOICE_DIR, tmp_path / "voices_cache")
        assert assembler.is_ready is True
        segments = SpeechText.outbound_success(12)
        raw = assembler.assemble_to_bytes(segments)
        assert raw is not None
        assert len(raw) > 0
        path1 = assembler.assemble(segments)
        assert path1 is not None and path1.exists()
        path2 = assembler.assemble(segments)
        assert path2 == path1
        assert len(list((tmp_path / "voices_cache").glob("*.wav"))) == 1
        with wave.open(str(path1), "rb") as wf:
            assert wf.getframerate() == 16000
            assert wf.getsampwidth() == 2
            assert wf.getnchannels() == 1
            assert wf.getnframes() * 2 == len(raw)

    def test_missing_key_returns_none(self, tmp_path: Path):
        assembler = VoiceAssembler(VOICE_DIR, tmp_path / "cache")
        assert assembler.missing_keys(["SYS_NO_DATA", "NO_SUCH_KEY"]) == [
            "NO_SUCH_KEY"
        ]
        assert assembler.assemble([]) is None
        assert assembler.assemble(["SYS_NO_DATA", "NO_SUCH_KEY"]) is None
        assert assembler.assemble_to_bytes(["NO_SUCH_KEY"]) is None

    def test_gap_between_segments(self, tmp_path: Path):
        assembler = VoiceAssembler(VOICE_DIR, tmp_path / "cache", gap_ms=30.0)
        first = assembler.assemble_to_bytes(["SYS_NO_DATA"])
        pair = assembler.assemble_to_bytes(["SYS_NO_DATA", "SYS_NO_DATA"])
        assert first is not None and pair is not None
        # 16000Hz * 30ms * 2字节 = 960 字节静音
        assert len(pair) == len(first) * 2 + 960

    def test_invalid_or_missing_manifest(self, tmp_path: Path):
        assert VoiceManifest.load(tmp_path) is None
        (tmp_path / "manifest.json").write_text("{bad json", encoding="utf-8")
        assert VoiceManifest.load(tmp_path) is None
        assembler = VoiceAssembler(tmp_path, tmp_path / "cache")
        assert assembler.is_ready is False
        assert assembler.assemble(["SYS_NO_DATA"]) is None

    def test_prune_cache_limit(self, tmp_path: Path, monkeypatch):
        assembler = VoiceAssembler(VOICE_DIR, tmp_path / "cache")
        monkeypatch.setattr(VoiceAssembler, "CACHE_LIMIT", 2)
        for key_count in range(3):
            segments = ["WORD_GONG", *SpeechText.number_segments(key_count), "WORD_JIAN"]
            assert assembler.assemble(segments) is not None
        files = list((tmp_path / "cache").glob("*.wav"))
        assert len(files) <= 2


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
        # 第一颗正在播放（占满成功池），第二颗成功音进入等待队列
        player.enqueue_scan_result(True, 70)
        assert player._scan_success_pool[0].play_count == 1
        assert len(player._pending_scan) == 1
        # 池中播放结束后自动播出排队的成功音
        player._scan_success_pool[0].playing = False
        player._on_scan_player_playing_changed(False)
        assert player._scan_success_pool[0].play_count == 2
        assert len(player._pending_scan) == 0

    def test_queue_overflow_keeps_error(self):
        player = self._make_player(1, 2)
        player.enqueue_scan_result(True, 70)  # 立即播放，占满成功池
        player.enqueue_scan_result(True, 70)  # 入队
        player.enqueue_scan_result(True, 70)  # 入队
        # 队列已满，再来成功音直接丢弃
        player.enqueue_scan_result(True, 70)
        assert len(player._pending_scan) == 2
        # 让失败池也处于忙状态，再来错误音：丢弃最旧的排队成功音，保证错误音保留
        player._scan_error_pool[0].playing = True
        player.enqueue_scan_result(False, 70)
        assert len(player._pending_scan) == 2
        assert any(is_success is False for is_success, _ in player._pending_scan)
