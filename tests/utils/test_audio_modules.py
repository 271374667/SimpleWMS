"""音频基础模块测试：整句文案拼装、系统语音引擎、音效资源与播放器队列。"""

from __future__ import annotations

import wave
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QLocale

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.sound_player import SoundPlayer, _EffectChannel
from src.common.audio.speech_text import SpeechText
from src.common.audio.system_tts import SystemTts
from src.core.constant import SOUND_DIR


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
            SpeechText.outbound_confirm(105, [7]) == "共一百零五件，第七波，请确认出库"
        )
        assert SpeechText.outbound_confirm(3, [2, 5]) == "共三件，多个波次，请确认出库"
        assert SpeechText.outbound_confirm(3, [2, 2]) == "共三件，第二波，请确认出库"
        assert SpeechText.outbound_confirm(2, []) == "共二件，请确认出库"

    def test_success_storage_return_phrases(self):
        assert SpeechText.outbound_success(12) == "出库成功，共十二件"
        assert SpeechText.storage_added(3, [1]) == "已添加三件，第一批"
        assert SpeechText.storage_added(20, [1, 2]) == "已添加二十件，多个批次"
        assert SpeechText.storage_confirm(2, [1, 2]) == "共二件，多个批次，请确认入库"
        assert SpeechText.storage_confirm(5, [3]) == "共五件，第三批，请确认入库"
        assert SpeechText.storage_success(1) == "入库成功，共一件"
        assert SpeechText.return_confirm(5) == "共五件，请确认退货"
        assert SpeechText.return_success(5) == "退货成功，共五件"
        assert SpeechText.ERR_SOLD == "商品已出库"
        assert SpeechText.SYS_NO_DATA == "当前没有数据"
        assert SpeechText.SYS_CLEARED == "当前表格已经清空"
        assert SpeechText.ERR_DUP == "请勿重复添加"
        assert SpeechText.SYS_ROW_DELETED == "已删除当前记录"
        # 确认类播报避开语气词「吗」
        for phrase in (
            SpeechText.outbound_confirm(2, [1]),
            SpeechText.storage_confirm(2, [1]),
            SpeechText.return_confirm(2),
            SpeechText.SYS_DB_IMPORT_CONFIRM,
            SpeechText.SYS_RESTORE_CONFIRM,
        ):
            assert "吗" not in phrase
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


class _FakeVoice:
    """模拟 QVoice。"""

    def __init__(self, name: str, locale: QLocale) -> None:
        self._name = name
        self._locale = locale

    def name(self) -> str:
        return self._name

    def locale(self) -> QLocale:
        return self._locale


class _FakeTextToSpeech:
    """模拟 QTextToSpeech：记录引擎、语音、语速与播报调用。"""

    class State:
        Error = "error"

    engines: list[str] = ["winrt", "sapi"]
    voices: dict[str, list[_FakeVoice]] = {}
    failed_engines: set[str] = set()
    instances: list["_FakeTextToSpeech"] = []

    @classmethod
    def availableEngines(cls) -> list[str]:
        return list(cls.engines)

    def __init__(self, engine_name: str) -> None:
        self.engine_name = engine_name
        self.parent = None
        self.voice = None
        self.rate = None
        self.volume = 0.0
        self.said: list[str] = []
        self.stop_count = 0
        self.deleted = False
        type(self).instances.append(self)

    def setParent(self, parent) -> None:
        self.parent = parent

    def state(self):
        return (
            self.State.Error
            if self.engine_name in type(self).failed_engines
            else "ready"
        )

    def errorString(self) -> str:
        return "boom"

    def availableVoices(self) -> list[_FakeVoice]:
        return list(type(self).voices.get(self.engine_name, []))

    def setVoice(self, voice) -> None:
        self.voice = voice

    def setRate(self, rate: float) -> None:
        self.rate = rate

    def setVolume(self, volume: float) -> None:
        self.volume = volume

    def say(self, text: str) -> None:
        self.said.append(text)

    def stop(self) -> None:
        self.stop_count += 1

    def deleteLater(self) -> None:
        self.deleted = True


@pytest.fixture
def fake_qt_tts(monkeypatch):
    zh_cn = QLocale(QLocale.Language.Chinese, QLocale.Country.China)
    en_us = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    _FakeTextToSpeech.engines = ["winrt", "sapi"]
    _FakeTextToSpeech.voices = {
        "winrt": [
            _FakeVoice("Microsoft Huihui", zh_cn),
            _FakeVoice("Microsoft Yaoyao", zh_cn),
            _FakeVoice("Microsoft Kangkang", zh_cn),
            _FakeVoice("English", en_us),
        ],
        "sapi": [
            _FakeVoice("Microsoft Huihui Desktop", zh_cn),
            _FakeVoice("Microsoft Zira Desktop", en_us),
        ],
    }
    _FakeTextToSpeech.failed_engines = set()
    _FakeTextToSpeech.instances = []
    monkeypatch.setattr("src.common.audio.system_tts.QTextToSpeech", _FakeTextToSpeech)
    return _FakeTextToSpeech


class TestSystemTts:
    def test_prefers_winrt_yaoyao_and_sets_rate(self, fake_qt_tts):
        engine = SystemTts()
        assert engine.is_available is True
        assert engine.engine_name == "winrt"
        assert engine.voice_name == "Microsoft Yaoyao"
        instance = fake_qt_tts.instances[-1]
        assert instance.voice.name() == "Microsoft Yaoyao"
        assert SystemTts.SPEAKING_RATE == 1.15
        assert SystemTts.RATE == pytest.approx(0.03)
        assert instance.rate == pytest.approx(SystemTts.RATE)

    def test_falls_back_to_other_chinese_voice_without_yaoyao(self, fake_qt_tts):
        fake_qt_tts.voices["winrt"] = [
            _FakeVoice(
                "Microsoft Huihui",
                QLocale(QLocale.Language.Chinese, QLocale.Country.China),
            )
        ]
        engine = SystemTts()
        assert engine.is_available is True
        assert engine.engine_name == "winrt"
        assert engine.voice_name == "Microsoft Huihui"

    def test_falls_back_to_sapi_when_winrt_unusable(self, fake_qt_tts):
        fake_qt_tts.failed_engines = {"winrt"}
        engine = SystemTts()
        assert engine.is_available is True
        assert engine.engine_name == "sapi"
        assert engine.voice_name == "Microsoft Huihui Desktop"

    def test_unavailable_when_no_chinese_voice(self, fake_qt_tts):
        en_us = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
        fake_qt_tts.voices = {
            "winrt": [_FakeVoice("English", en_us)],
            "sapi": [_FakeVoice("Zira", en_us)],
        }
        engine = SystemTts()
        assert engine.is_available is False
        assert engine.engine_name == ""
        assert engine.voice_name == ""

    def test_say_volume_stop_and_shutdown(self, fake_qt_tts):
        engine = SystemTts()
        instance = fake_qt_tts.instances[-1]
        engine.set_volume(150)
        assert instance.volume == 1.0
        engine.set_volume(-10)
        assert instance.volume == 0.0
        engine.set_volume(35)
        assert instance.volume == pytest.approx(0.35)
        engine.say("第一句")
        engine.say("第二句")
        assert instance.said == ["第一句", "第二句"]
        assert instance.stop_count == 2
        engine.shutdown()
        assert engine.is_available is False
        assert instance.stop_count == 3
        assert instance.deleted is True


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
        self.audio_devices: list[object] = []
        self.playingChanged = _FakeSignal()
        self.emit_on_play = emit_on_play
        self.defer_play = defer_play

    def setAudioDevice(self, device: object) -> None:
        self.audio_devices.append(device)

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

    def test_set_audio_device_propagates_to_all_players(
        self, monkeypatch, tmp_path: Path
    ):
        player, created = self._make_sound_player(monkeypatch, tmp_path)
        device = object()
        player.set_audio_device(device)
        assert all(item.audio_devices == [device] for item in created)
        # 初始化时指定设备会让所有发声单元在加载音效前就绑定该设备
        created.clear()
        SoundPlayer(tmp_path, device)
        assert created and all(item.audio_devices == [device] for item in created)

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
