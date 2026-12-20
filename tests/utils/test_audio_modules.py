"""音频基础模块测试：整句文案拼装、TTS 引擎缓存/后处理、音效资源与播放器队列。"""

from __future__ import annotations

import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer, _EffectChannel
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
            SpeechText.outbound_confirm(105, [7]) == "共一百零五件，第七波，确认出库吗"
        )
        assert SpeechText.outbound_confirm(3, [2, 5]) == "共三件，多个波次，确认出库吗"
        assert SpeechText.outbound_confirm(3, [2, 2]) == "共三件，第二波，确认出库吗"
        assert SpeechText.outbound_confirm(2, []) == "共二件，确认出库吗"

    def test_success_storage_return_phrases(self):
        assert SpeechText.outbound_success(12) == "出库成功，共十二件"
        assert SpeechText.storage_added(3, [1]) == "已添加三件，第一批"
        assert SpeechText.storage_added(20, [1, 2]) == "已添加二十件，多个批次"
        assert SpeechText.storage_confirm(2, [1, 2]) == "共二件，多个批次，确认入库吗"
        assert SpeechText.storage_confirm(5, [3]) == "共五件，第三批，确认入库吗"
        assert SpeechText.storage_success(1) == "入库成功，共一件"
        assert SpeechText.return_confirm(5) == "共五件，确认退货吗"
        assert SpeechText.return_success(5) == "退货成功，共五件"
        assert SpeechText.ERR_SOLD == "商品已出库"
        assert SpeechText.SYS_NO_DATA == "当前没有数据"
        assert SpeechText.SYS_CLEARED == "当前表格已经清空"
        assert SpeechText.ERR_DUP == "请勿重复添加"
        assert SpeechText.SYS_ROW_DELETED == "已删除当前记录"
        # 除自然分句外，静态文案不应靠逗号切出短词碎片
        for phrase in (
            SpeechText.SYS_RETURN_ON,
            SpeechText.SYS_CLEARED,
            SpeechText.SYS_VOICE_ON,
            SpeechText.SYS_EXPORT_SUCCESS,
            SpeechText.SYS_DB_EXPORT_SUCCESS,
            SpeechText.ERR_BARCODE,
            SpeechText.ERR_STORAGE_FAIL,
        ):
            assert "，" not in phrase


@pytest.mark.skipif(not SOUND_DIR.is_dir(), reason="音效资源为本地生成，不入 Git 追踪")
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
            "theresa.onnx",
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


class _FakeSignal:
    """模拟 Qt 信号：记录槽函数并支持手动发射。"""

    def __init__(self) -> None:
        self._callbacks: list[Callable[[], None]] = []

    def connect(self, callback: Callable[[], None]) -> None:
        self._callbacks.append(callback)

    def emit(self) -> None:
        for callback in list(self._callbacks):
            callback()


class _FakeEffectPlayer:
    """模拟 QSoundEffect，记录播放状态、次数与音量。"""

    def __init__(self, *, emit_on_play: bool = False, defer_play: bool = False) -> None:
        self.playing = False
        self.play_count = 0
        self.stop_count = 0
        self.volume = 0.0
        self.source = ""
        self.playingChanged = _FakeSignal()
        self.emit_on_play = emit_on_play
        self.defer_play = defer_play

    def isPlaying(self) -> bool:
        return self.playing

    def setSource(self, url) -> None:
        self.source = url.toLocalFile()

    def stop(self) -> None:
        self.playing = False
        self.stop_count += 1

    def setVolume(self, volume: float) -> None:
        self.volume = volume

    def play(self) -> None:
        self.play_count += 1
        if self.defer_play:
            return
        self.playing = True
        if self.emit_on_play:
            self.playingChanged.emit()

    def finish(self) -> None:
        self.playing = False
        self.playingChanged.emit()


class TestEffectChannel:
    def test_polyphony_plays_same_effect_concurrently(self):
        first = _FakeEffectPlayer()
        second = _FakeEffectPlayer()
        channel = _EffectChannel([first, second], 4)
        channel.play(0.7)
        channel.play(0.8)
        assert first.play_count == 1
        assert second.play_count == 1
        assert first.stop_count == 0
        assert second.stop_count == 0
        assert first.isPlaying() and second.isPlaying()
        assert first.volume == 0.7
        assert second.volume == 0.8

    def test_busy_channel_queues_without_truncating(self):
        player = _FakeEffectPlayer()
        channel = _EffectChannel([player], 8)
        channel.play(0.5)
        channel.play(0.6)
        channel.play(0.7)
        assert player.play_count == 1
        assert player.stop_count == 0
        assert len(channel._pending) == 2
        player.finish()
        assert player.play_count == 2
        assert player.volume == 0.6
        assert len(channel._pending) == 1
        player.finish()
        assert player.play_count == 3
        assert player.volume == 0.7
        assert len(channel._pending) == 0

    def test_queue_overflow_drops_new_normal_request(self):
        player = _FakeEffectPlayer()
        channel = _EffectChannel([player], 2)
        channel.play(0.5)
        for volume in (0.6, 0.7, 0.8):
            channel.play(volume)
        assert len(channel._pending) == 2
        assert [request.volume for request in channel._pending] == [0.6, 0.7]

    def test_queue_overflow_keeps_protected_requests(self):
        player = _FakeEffectPlayer()
        channel = _EffectChannel([player], 2)
        channel.play(0.5)
        channel.play(0.6)
        channel.play(0.7)
        channel.play(0.8, protected=True)
        assert [request.volume for request in channel._pending] == [0.7, 0.8]
        channel.play(0.9, protected=True)
        channel.play(1.0, protected=True)
        assert len(channel._pending) == 2
        assert all(request.protected for request in channel._pending)

    def test_synchronous_playing_changed_does_not_duplicate_pending(self):
        player = _FakeEffectPlayer(emit_on_play=True)
        channel = _EffectChannel([player], 8)
        channel.play(0.5)
        channel.play(0.6)
        channel.play(0.7)
        assert player.play_count == 1
        player.finish()
        assert player.play_count == 2
        assert len(channel._pending) == 1
        player.finish()
        assert player.play_count == 3
        assert len(channel._pending) == 0

    def test_loading_player_not_reused_before_playback_starts(self):
        first = _FakeEffectPlayer(defer_play=True)
        second = _FakeEffectPlayer(defer_play=True)
        channel = _EffectChannel([first, second], 4)
        channel.play(0.5)
        assert first.play_count == 1
        assert first.isPlaying() is False
        channel.play(0.6)
        assert first.play_count == 1
        assert second.play_count == 1

    def test_stop_all_clears_queue_and_stops_players(self):
        first = _FakeEffectPlayer()
        second = _FakeEffectPlayer()
        channel = _EffectChannel([first, second], 4)
        channel.play(0.5)
        channel.play(0.5)
        channel.play(0.5)
        channel.stop_all()
        assert not first.isPlaying()
        assert not second.isPlaying()
        assert len(channel._pending) == 0


class TestSoundPlayerUnified:
    def _make_sound_player(
        self, monkeypatch, tmp_path: Path
    ) -> tuple[SoundPlayer, list[_FakeEffectPlayer]]:
        created: list[_FakeEffectPlayer] = []

        def factory() -> _FakeEffectPlayer:
            player = _FakeEffectPlayer()
            created.append(player)
            return player

        monkeypatch.setattr("src.common.audio.sound_player.QSoundEffect", factory)
        (tmp_path / "mc_error.wav").write_bytes(b"RIFF")
        (tmp_path / "mc_click.wav").write_bytes(b"RIFF")
        (tmp_path / "mc_scan_success.wav").write_bytes(b"RIFF")
        player = SoundPlayer(tmp_path)
        return player, created

    def test_shared_effect_channels_and_scan_results(self, monkeypatch, tmp_path: Path):
        player, created = self._make_sound_player(monkeypatch, tmp_path)
        assert player.is_available is True
        assert set(player._channels) == {
            "mc_error.wav",
            "mc_click.wav",
            "mc_scan_success.wav",
        }
        # 三个音效文件各 4 个并发发声单元，再加 1 个语音通道发声单元
        assert len(created) == SoundPlayer.POLYPHONY * 3 + 1
        error_players = player._channels["mc_error.wav"]._players
        success_players = player._channels["mc_scan_success.wav"]._players

        player.play(SoundEffect.ERROR, 50)
        player.play(SoundEffect.SCAN_ERROR, 70)
        player.enqueue_scan_result(True, 60)
        assert error_players[0].play_count == 1
        assert error_players[1].play_count == 1
        assert success_players[0].play_count == 1
        assert error_players[0].isPlaying()
        assert error_players[1].isPlaying()
        assert error_players[0].stop_count == 0
        assert error_players[0].volume == 0.5
        assert error_players[1].volume == 0.7
        assert success_players[0].volume == 0.6

    def test_scan_queue_overflow_preserves_failure(self, monkeypatch, tmp_path: Path):
        player, _ = self._make_sound_player(monkeypatch, tmp_path)
        channel = player._channels["mc_error.wav"]
        monkeypatch.setattr(channel, "_queue_limit", 2)
        for _ in channel._players:
            channel.play(0.5)
        assert all(item.isPlaying() for item in channel._players)
        channel.play(0.5)
        channel.play(0.5)
        player.enqueue_scan_result(False, 80)
        assert len(channel._pending) == 2
        assert channel._pending[-1].protected is True
        assert channel._pending[-1].volume == 0.8

    def test_voice_interrupts_and_stop_all(self, monkeypatch, tmp_path: Path):
        player, _ = self._make_sound_player(monkeypatch, tmp_path)
        voice_player = player._voice_channel._player
        first_wav = tmp_path / "first.wav"
        second_wav = tmp_path / "second.wav"
        first_wav.write_bytes(b"RIFF")
        second_wav.write_bytes(b"RIFF")
        player.play_wav(first_wav, 80)
        assert voice_player.play_count == 1
        assert voice_player.stop_count == 1
        assert Path(voice_player.source) == first_wav.resolve()
        player.play_wav(second_wav, 40)
        assert voice_player.play_count == 2
        assert voice_player.stop_count == 2
        assert voice_player.volume == 0.4
        player.stop_all()
        assert voice_player.stop_count == 3
        assert all(
            not item.isPlaying()
            for channel in player._channels.values()
            for item in channel._players
        )
