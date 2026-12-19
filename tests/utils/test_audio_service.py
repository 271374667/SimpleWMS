"""AudioService 与 AudioClickFilter 测试（使用假播放器/假合成引擎，不产生真实声音）。"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from src.common.audio.audio_settings import AudioSettings
from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.utils.audio_click_filter import AudioClickFilter
from src.utils.audio_service import AudioService


class FakePlayer:
    def __init__(self) -> None:
        self.available = True
        self.effects: list[tuple[SoundEffect, int]] = []
        self.scan_results: list[tuple[bool, int]] = []
        self.wavs: list[tuple[Path, int]] = []
        self.stopped = 0
        self.fail_wav = False

    @property
    def is_available(self) -> bool:
        return self.available

    def play(self, effect: SoundEffect, volume: int) -> None:
        self.effects.append((effect, volume))

    def enqueue_scan_result(self, is_success: bool, volume: int) -> None:
        self.scan_results.append((is_success, volume))

    def play_wav(self, path: Path, volume: int) -> None:
        if self.fail_wav:
            raise RuntimeError("boom")
        self.wavs.append((path, volume))

    def stop_all(self) -> None:
        self.stopped += 1


class FakeEngine:
    def __init__(
        self, cached: dict[str, Path] | None = None, *, available: bool = True
    ) -> None:
        self.cached = cached or {}
        self.available = available
        self.synthesized: list[str] = []

    @property
    def is_available(self) -> bool:
        return self.available

    def ensure_cached(self, text: str) -> Path | None:
        return self.cached.get(text)

    def synthesize_to_wav(self, text: str) -> Path | None:
        self.synthesized.append(text)
        return None


@pytest.fixture
def service(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(AudioService, "_initialize_backend", lambda self: None)
    svc = AudioService()
    svc._backend_ready = True
    svc._player = FakePlayer()
    wav_path = tmp_path / "out.wav"
    wav_path.write_bytes(b"RIFF")
    svc._tts_engine = FakeEngine({SpeechText.SYS_NO_DATA: wav_path})
    return svc


class TestAudioService:
    def test_settings_gates_effects_and_voice(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=False,
                voice_enabled=False,
                sound_volume=50,
                voice_volume=60,
            )
        )
        service.play_effect(SoundEffect.CLICK)
        service.play_scan_result(True)
        service.speak(SpeechText.SYS_NO_DATA)
        service.prefetch(SpeechText.SYS_NO_DATA)
        assert service._player.effects == []
        assert service._player.scan_results == []
        assert service._player.wavs == []
        assert service._latest_speak is None

    def test_play_effect_and_scan_result(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=True,
                voice_enabled=True,
                sound_volume=35,
                voice_volume=80,
            )
        )
        service.play_effect(SoundEffect.ERROR)
        service.play_scan_result(False)
        service.play_scan_result(True)
        assert service._player.effects == [(SoundEffect.ERROR, 35)]
        assert service._player.scan_results == [(False, 35), (True, 35)]

    def test_speak_cached_plays_immediately(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=True,
                voice_enabled=True,
                sound_volume=35,
                voice_volume=80,
            )
        )
        service.speak(SpeechText.SYS_NO_DATA)
        assert service._player.wavs == [
            (service._tts_engine.cached[SpeechText.SYS_NO_DATA], 80)
        ]
        assert service._latest_speak is None

    def test_speak_uncached_queues_latest_job(self, service):
        service._tts_engine = FakeEngine({})
        service.apply_settings(AudioSettings())
        service.speak("第一句")
        service.speak("第二句")
        assert service._latest_speak is not None
        assert service._latest_speak.text == "第二句"
        assert service._speak_token == 2
        assert service._player.wavs == []

    def test_unavailable_engine_does_not_queue(self, service):
        service._tts_engine = FakeEngine({}, available=False)
        service.apply_settings(AudioSettings())
        service.speak("没有模型")
        assert service._latest_speak is None
        assert service._player.wavs == []

    def test_prefetch_queues_once(self, service):
        service._tts_engine = FakeEngine({})
        service.apply_settings(AudioSettings())
        service.prefetch("确认出库")
        service.prefetch("确认出库")
        assert list(service._pending_prefetch) == ["确认出库"]

    def test_test_voice_ignores_voice_switch(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=True,
                voice_enabled=False,
                sound_volume=35,
                voice_volume=65,
            )
        )
        service.test_voice()
        assert service._latest_speak is not None
        assert service._latest_speak.text == SpeechText.SYS_VOICE_ON

    def test_exceptions_are_swallowed(self, service):
        service._player.fail_wav = True
        service.speak(SpeechText.SYS_NO_DATA)
        service.shutdown()
        assert service._player.stopped == 1

    def test_offscreen_environment_disables_backend(self, monkeypatch):
        AudioService.reset_instance()
        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
        svc = AudioService()
        assert svc.is_ready is False
        svc.play_effect(SoundEffect.CLICK)
        svc.play_scan_result(True)
        svc.speak(SpeechText.SYS_NO_DATA)
        AudioService.reset_instance()


class TestAudioClickFilter:
    def test_click_on_button_plays_click_effect(self, qapp, monkeypatch):
        calls: list[SoundEffect] = []

        class FakeService:
            @classmethod
            def instance(cls) -> "FakeService":
                return cls()

            def play_effect(self, effect: SoundEffect) -> None:
                calls.append(effect)

        monkeypatch.setattr(
            "src.utils.audio_click_filter.AudioService.instance",
            classmethod(lambda cls: FakeService()),
        )
        button = QPushButton("测试")
        button.resize(80, 30)
        button.show()
        click_filter = AudioClickFilter(qapp)
        try:
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            assert calls == [SoundEffect.CLICK]
        finally:
            qapp.removeEventFilter(click_filter)
            button.deleteLater()
