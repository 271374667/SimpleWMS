"""AudioService 与 AudioClickFilter 测试（使用假播放器，不产生真实声音）。"""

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


class FakeAssembler:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.prefetched: list[list[str]] = []
        self.assembled: list[list[str]] = []

    @property
    def is_ready(self) -> bool:
        return self.path is not None

    def prefetch(self, segments: list[str]) -> None:
        self.prefetched.append(list(segments))

    def assemble(self, segments: list[str]) -> Path | None:
        self.assembled.append(list(segments))
        return self.path


@pytest.fixture
def service(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(AudioService, "_initialize_backend", lambda self: None)
    svc = AudioService()
    svc._backend_ready = True
    svc._player = FakePlayer()
    wav_path = tmp_path / "out.wav"
    wav_path.write_bytes(b"RIFF")
    svc._assembler = FakeAssembler(wav_path)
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
        service.speak(SpeechText.fixed(SpeechText.SYS_NO_DATA))
        service.prefetch(SpeechText.fixed(SpeechText.SYS_NO_DATA))
        assert service._player.effects == []
        assert service._player.scan_results == []
        assert service._player.wavs == []
        assert service._assembler.prefetched == []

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

    def test_speak_and_prefetch(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=True,
                voice_enabled=True,
                sound_volume=35,
                voice_volume=80,
            )
        )
        segments = SpeechText.outbound_success(12)
        service.prefetch(segments)
        service.speak(segments)
        assert service._assembler.prefetched == [segments]
        assert service._assembler.assembled == [segments]
        assert service._player.wavs == [(service._assembler.path, 80)]

    def test_speak_missing_path_does_not_play(self, service):
        service._assembler.path = None
        service._settings = AudioSettings()
        service.speak(SpeechText.fixed(SpeechText.SYS_NO_DATA))
        assert service._player.wavs == []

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
        assert service._player.wavs
        assert service._player.wavs[0][1] == 65

    def test_exceptions_are_swallowed(self, service):
        service._player.fail_wav = True
        service.speak(SpeechText.fixed(SpeechText.SYS_NO_DATA))
        # 不抛出异常即通过
        service.shutdown()
        assert service._player.stopped == 1

    def test_offscreen_environment_disables_backend(self, monkeypatch):
        AudioService.reset_instance()
        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
        svc = AudioService()
        assert svc.is_ready is False
        svc.play_effect(SoundEffect.CLICK)
        svc.play_scan_result(True)
        svc.speak(SpeechText.fixed(SpeechText.SYS_NO_DATA))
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
