"""AudioService 与 AudioUiFilter 测试（使用假播放器/假系统语音，不产生真实声音）。"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QContextMenuEvent, QFocusEvent, QIcon, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QListWidget,
    QPushButton,
    QSlider,
    QTableWidgetItem,
)
from qfluentwidgets import (
    CheckBox,
    ComboBox,
    EditableComboBox,
    ElevatedCardWidget,
    LineEdit,
    NavigationInterface,
    NavigationPushButton,
    OptionsSettingCard,
    RadioButton,
    SpinBox,
    SwitchButton,
    TableWidget,
)

from src.common.audio.audio_settings import AudioSettings
from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.utils.audio_ui_filter import AudioUiFilter
from src.config import cfg
from src.utils.audio_service import AudioService


class FakePlayer:
    def __init__(self) -> None:
        self.available = True
        self.effects: list[tuple[SoundEffect, int]] = []
        self.scan_results: list[tuple[bool, int]] = []
        self.stopped = 0
        self.audio_devices: list[object] = []

    def set_audio_device(self, device: object) -> None:
        self.audio_devices.append(device)

    @property
    def is_available(self) -> bool:
        return self.available

    def play(self, effect: SoundEffect, volume: int) -> None:
        self.effects.append((effect, volume))

    def enqueue_scan_result(self, is_success: bool, volume: int) -> None:
        self.scan_results.append((is_success, volume))

    def stop_all(self) -> None:
        self.stopped += 1


class FakeTts:
    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.said: list[str] = []
        self.volumes: list[int] = []
        self.stopped = 0
        self.shutdown_count = 0
        self.fail_say = False

    @property
    def is_available(self) -> bool:
        return self.available

    def set_volume(self, volume: int) -> None:
        self.volumes.append(volume)

    def say(self, text: str) -> None:
        if self.fail_say:
            raise RuntimeError("boom")
        self.said.append(text)

    def stop(self) -> None:
        self.stopped += 1

    def shutdown(self) -> None:
        self.shutdown_count += 1


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(AudioService, "_initialize_backend", lambda self: None)
    svc = AudioService()
    svc._backend_ready = True
    svc._player = FakePlayer()
    svc._tts = FakeTts()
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
        assert service._tts.said == []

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

    def test_speak_uses_system_tts_and_volume_setting(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=True,
                voice_enabled=True,
                sound_volume=35,
                voice_volume=80,
            )
        )
        service.speak(SpeechText.SYS_NO_DATA)
        assert service._tts.said == [SpeechText.SYS_NO_DATA]
        assert service._tts.volumes[-1] == 80

    def test_speak_latest_replaces_previous(self, service):
        service.apply_settings(AudioSettings())
        service.speak("第一句")
        service.speak("第二句")
        assert service._tts.said == ["第一句", "第二句"]

    def test_unavailable_engine_does_not_speak(self, service):
        service._tts = FakeTts(available=False)
        service.apply_settings(AudioSettings())
        service.speak("没有模型")
        assert service._tts.said == []

    def test_prefetch_is_noop(self, service):
        service.apply_settings(AudioSettings())
        service.prefetch("请确认出库")
        assert service._tts.said == []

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
        assert service._tts.said == [SpeechText.SYS_VOICE_ON]
        assert service._tts.volumes[-1] == 65

    def test_settings_update_system_tts_volume(self, service):
        service.apply_settings(
            AudioSettings(
                sound_enabled=True,
                voice_enabled=True,
                sound_volume=35,
                voice_volume=42,
            )
        )
        assert service._tts.volumes[-1] == 42

    def test_exceptions_are_swallowed(self, service):
        service.apply_settings(AudioSettings())
        service._tts.fail_say = True
        service.speak(SpeechText.SYS_NO_DATA)
        service.shutdown()
        assert service._tts.shutdown_count == 1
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

    def test_has_audio_output_device_reflects_available_outputs(self, monkeypatch):
        class FakeDevice:
            def __init__(
                self, is_null: bool, device_id: bytes = b"dev", description: str = "扬声器"
            ) -> None:
                self._is_null = is_null
                self._id = device_id
                self._description = description

            def isNull(self) -> bool:
                return self._is_null

            def id(self) -> bytes:
                return self._id

            def description(self) -> str:
                return self._description

        class FakeMediaDevices:
            outputs = [FakeDevice(False)]
            default = FakeDevice(False)

            @staticmethod
            def audioOutputs() -> list[FakeDevice]:
                return FakeMediaDevices.outputs

            @staticmethod
            def defaultAudioOutput() -> FakeDevice:
                return FakeMediaDevices.default

        monkeypatch.setattr(
            "src.utils.audio_service.QMediaDevices", FakeMediaDevices
        )
        assert AudioService.has_audio_output_device() is True
        assert AudioService.list_audio_output_devices() == [("dev", "扬声器")]
        FakeMediaDevices.outputs = [FakeDevice(True)]
        assert AudioService.has_audio_output_device() is False

    def test_resolve_audio_output_device_uses_selection_or_default(self, monkeypatch):
        class FakeDevice:
            def __init__(self, device_id: bytes, is_default: bool = False) -> None:
                self._id = device_id
                self._is_default = is_default

            def isNull(self) -> bool:
                return False

            def id(self) -> bytes:
                return self._id

        default = FakeDevice(b"default", is_default=True)
        selected = FakeDevice(b"usb")
        other = FakeDevice(b"hdmi")

        class FakeMediaDevices:
            @staticmethod
            def audioOutputs() -> list[FakeDevice]:
                return [default, selected, other]

            @staticmethod
            def defaultAudioOutput() -> FakeDevice:
                return default

        monkeypatch.setattr(
            "src.utils.audio_service.QMediaDevices", FakeMediaDevices
        )
        assert AudioService.resolve_audio_output_device("") is default
        assert AudioService.resolve_audio_output_device("usb") is selected
        assert AudioService.resolve_audio_output_device("missing") is default

    def test_reload_settings_applies_selected_output_device(self, service, monkeypatch):
        fake_device = object()
        monkeypatch.setattr(
            AudioService,
            "resolve_audio_output_device",
            staticmethod(lambda device_id: fake_device),
        )
        cfg.set(cfg.audio_output_device, "usb")
        service.reload_settings()
        assert service._player.audio_devices == [fake_device]

    def test_apply_settings_applies_output_device(self, service, monkeypatch):
        fake_device = object()
        seen: list[str] = []

        def resolve(device_id: str) -> object:
            seen.append(device_id)
            return fake_device

        monkeypatch.setattr(
            AudioService,
            "resolve_audio_output_device",
            staticmethod(resolve),
        )
        service.apply_settings(AudioSettings(output_device_id="hdmi"))
        assert service._player.audio_devices == [fake_device]
        assert seen == ["hdmi"]

    def test_no_audio_output_device_keeps_settings_and_skips_backend(
        self, monkeypatch
    ):
        AudioService.reset_instance()
        monkeypatch.setenv("QT_QPA_PLATFORM", "")
        monkeypatch.setattr(
            AudioService,
            "has_audio_output_device",
            staticmethod(lambda: False),
        )
        cfg.set(cfg.sound_enabled, True)
        cfg.set(cfg.voice_enabled, True)
        try:
            svc = AudioService()
            assert svc.is_audio_device_missing is True
            assert svc.is_ready is False
            assert svc._player is None
            assert svc._tts is None
            # 设置项保持原值，仅由界面置灰禁用，不做配置写回
            assert cfg.get(cfg.sound_enabled) is True
            assert cfg.get(cfg.voice_enabled) is True
            assert svc.settings.sound_enabled is True
            assert svc.settings.voice_enabled is True
        finally:
            AudioService.reset_instance()


class TestAudioUiFilter:
    @staticmethod
    def _mouse_event(event_type: QEvent.Type) -> QMouseEvent:
        return QMouseEvent(
            event_type,
            QPointF(5, 5),
            QPointF(5, 5),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

    def _setup(self, qapp, monkeypatch):
        calls: list[SoundEffect] = []

        class FakeService:
            def play_effect(self, effect: SoundEffect) -> None:
                calls.append(effect)

        fake = FakeService()
        monkeypatch.setattr(
            "src.utils.audio_ui_filter.AudioService.instance",
            classmethod(lambda cls: fake),
        )
        return AudioUiFilter(qapp), calls

    def test_button_click_and_context_menu(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        button = QPushButton("测试")
        button.resize(80, 30)
        ui_filter.eventFilter(button, self._mouse_event(QEvent.Type.MouseButtonRelease))
        assert calls[-1] is SoundEffect.CLICK
        ui_filter.eventFilter(
            button,
            QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5)
            ),
        )
        assert calls[-1] is SoundEffect.MENU_OPEN
        qapp.removeEventFilter(ui_filter)
        button.deleteLater()

    def test_combo_and_editable_combo_drop_button(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        combo = ComboBox()
        combo.resize(120, 32)
        ui_filter.eventFilter(combo, self._mouse_event(QEvent.Type.MouseButtonRelease))
        assert calls[-1] is SoundEffect.COMBO_OPEN
        editable = EditableComboBox()
        editable.resize(120, 32)
        ui_filter.eventFilter(
            editable.dropButton,
            self._mouse_event(QEvent.Type.MouseButtonRelease),
        )
        assert calls[-1] is SoundEffect.COMBO_OPEN
        qapp.removeEventFilter(ui_filter)
        combo.deleteLater()
        editable.deleteLater()

    def test_slider_grab_and_release(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.resize(120, 24)
        ui_filter.eventFilter(slider, self._mouse_event(QEvent.Type.MouseButtonPress))
        assert calls[-1] is SoundEffect.SLIDER_GRAB
        ui_filter.eventFilter(slider, self._mouse_event(QEvent.Type.MouseButtonRelease))
        assert calls[-1] is SoundEffect.SLIDER_RELEASE
        qapp.removeEventFilter(ui_filter)
        slider.deleteLater()

    def test_switch_on_and_off(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        switch = SwitchButton()
        switch.resize(100, 22)
        switch.setChecked(False)
        ui_filter.eventFilter(switch, self._mouse_event(QEvent.Type.MouseButtonRelease))
        switch.setChecked(True)
        qapp.processEvents()
        assert calls[-1] is SoundEffect.SWITCH_ON
        ui_filter.eventFilter(switch, self._mouse_event(QEvent.Type.MouseButtonRelease))
        switch.setChecked(False)
        qapp.processEvents()
        assert calls[-1] is SoundEffect.SWITCH_OFF
        qapp.removeEventFilter(ui_filter)
        switch.deleteLater()

    def test_checkbox_on_and_off(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        check = CheckBox("选项")
        check.resize(100, 24)
        check.setChecked(False)
        ui_filter.eventFilter(check, self._mouse_event(QEvent.Type.MouseButtonRelease))
        check.setChecked(True)
        qapp.processEvents()
        assert calls[-1] is SoundEffect.CHECK_ON
        ui_filter.eventFilter(check, self._mouse_event(QEvent.Type.MouseButtonRelease))
        check.setChecked(False)
        qapp.processEvents()
        assert calls[-1] is SoundEffect.CHECK_OFF
        qapp.removeEventFilter(ui_filter)
        check.deleteLater()

    def test_navigation_button_plays_nav_sound(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        nav = NavigationPushButton(QIcon(), "主页", False)
        nav.resize(120, 40)
        ui_filter.eventFilter(nav, self._mouse_event(QEvent.Type.MouseButtonRelease))
        assert calls[-1] is SoundEffect.NAV
        qapp.removeEventFilter(ui_filter)
        nav.deleteLater()

    def test_selected_navigation_button_does_not_play_nav_sound(
        self, qapp, monkeypatch
    ):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        nav = NavigationPushButton(QIcon(), "主页", True)
        nav.resize(120, 40)
        nav.setSelected(True)
        before = len(calls)
        ui_filter.eventFilter(nav, self._mouse_event(QEvent.Type.MouseButtonRelease))
        assert len(calls) == before
        qapp.removeEventFilter(ui_filter)
        nav.deleteLater()

    def test_dialog_show_plays_question(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        dialog = QDialog()
        ui_filter.eventFilter(dialog, QEvent(QEvent.Type.Show))
        assert calls[-1] is SoundEffect.QUESTION
        qapp.removeEventFilter(ui_filter)
        dialog.deleteLater()

    def test_expandable_setting_card_on_and_off(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        card = OptionsSettingCard(
            cfg.home_retrieval_brand_count,
            QIcon(),
            "首页出库品牌排行",
            "描述",
            ["前五个品牌", "前十个品牌"],
            None,
        )
        card.resize(400, 80)
        card.setExpand(True)
        card.card.resize(400, 60)
        ui_filter.eventFilter(
            card.card, self._mouse_event(QEvent.Type.MouseButtonRelease)
        )
        qapp.processEvents()
        assert calls[-1] is SoundEffect.EXPAND_ON
        card.setExpand(False)
        ui_filter.eventFilter(
            card.card, self._mouse_event(QEvent.Type.MouseButtonRelease)
        )
        qapp.processEvents()
        assert calls[-1] is SoundEffect.EXPAND_OFF
        qapp.removeEventFilter(ui_filter)
        card.deleteLater()

    def test_radio_button_plays_option_select(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        radio = RadioButton("选项")
        radio.resize(100, 24)
        radio.setChecked(False)
        ui_filter.eventFilter(radio, self._mouse_event(QEvent.Type.MouseButtonRelease))
        radio.setChecked(True)
        qapp.processEvents()
        assert calls[-1] is SoundEffect.OPTION_SELECT
        qapp.removeEventFilter(ui_filter)
        radio.deleteLater()

    def test_home_card_click_plays_card_sound(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        card = ElevatedCardWidget()
        card.resize(160, 100)
        ui_filter.eventFilter(card, self._mouse_event(QEvent.Type.MouseButtonRelease))
        assert calls[-1] is SoundEffect.CARD_CLICK
        qapp.removeEventFilter(ui_filter)
        card.deleteLater()

    def test_sidebar_expand_and_collapse_sounds(self, qapp, monkeypatch):
        from qfluentwidgets.components.navigation.navigation_panel import (
            NavigationDisplayMode,
        )

        ui_filter, calls = self._setup(qapp, monkeypatch)
        nav = NavigationInterface()
        nav.panel.setMinimumExpandWidth(0)
        nav.resize(400, 300)
        nav.show()
        qapp.processEvents()
        menu_button = nav.panel.menuButton
        menu_button.resize(40, 36)
        nav.panel.displayMode = NavigationDisplayMode.EXPAND
        ui_filter.eventFilter(
            menu_button, self._mouse_event(QEvent.Type.MouseButtonRelease)
        )
        qapp.processEvents()
        assert calls[-1] is SoundEffect.SIDEBAR_OPEN
        nav.panel.displayMode = NavigationDisplayMode.COMPACT
        ui_filter.eventFilter(
            menu_button, self._mouse_event(QEvent.Type.MouseButtonRelease)
        )
        qapp.processEvents()
        assert calls[-1] is SoundEffect.SIDEBAR_CLOSE
        qapp.removeEventFilter(ui_filter)
        nav.close()
        nav.deleteLater()

    def test_slider_drag_plays_throttled_tick(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.resize(120, 24)
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(5, 5),
            QPointF(5, 5),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        ui_filter.eventFilter(slider, move)
        ui_filter.eventFilter(slider, move)
        assert calls.count(SoundEffect.SLIDER_TICK) == 1
        qapp.removeEventFilter(ui_filter)
        slider.deleteLater()

    def test_table_row_click_plays_only_for_new_data_row(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        table = TableWidget()
        table.setRowCount(20)
        table.setColumnCount(3)
        table.setItem(0, 0, QTableWidgetItem("A"))
        table.setItem(1, 0, QTableWidgetItem("B"))
        table.resize(240, 400)
        table.show()
        qapp.processEvents()

        def _click(row: int, column: int) -> None:
            pos = table.visualRect(table.model().index(row, column)).center()
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            qapp.processEvents()

        _click(0, 0)
        assert calls.count(SoundEffect.ROW_SELECT) == 1
        # 同一行切换列不重复播放
        _click(0, 2)
        assert calls.count(SoundEffect.ROW_SELECT) == 1
        # 点击另一条有数据的行播放
        _click(1, 0)
        assert calls.count(SoundEffect.ROW_SELECT) == 2
        # 点击无数据的占位空行不播放
        _click(5, 0)
        assert calls.count(SoundEffect.ROW_SELECT) == 2
        qapp.removeEventFilter(ui_filter)
        table.close()
        table.deleteLater()

    def test_table_empty_text_items_do_not_play_row_select(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        table = TableWidget()
        table.setRowCount(5)
        table.setColumnCount(3)
        table.setItem(0, 0, QTableWidgetItem("A"))
        table.setItem(1, 0, QTableWidgetItem(""))
        table.setItem(2, 0, QTableWidgetItem("   "))
        table.resize(240, 300)
        table.show()
        qapp.processEvents()

        def _click(row: int) -> None:
            pos = table.visualRect(table.model().index(row, 0)).center()
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            qapp.processEvents()

        _click(1)
        _click(2)
        assert calls == []
        _click(0)
        assert calls.count(SoundEffect.ROW_SELECT) == 1
        qapp.removeEventFilter(ui_filter)
        table.close()
        table.deleteLater()

    def test_list_widget_row_data_check_does_not_raise(self, qapp):
        widget = QListWidget()
        widget.addItem("条目一")
        widget.resize(200, 200)
        widget.show()
        qapp.processEvents()
        index = widget.model().index(0, 0)
        # QListWidget 内置模型的 columnCount 不可直接调用，检查行数据时不应抛异常
        assert AudioUiFilter._row_has_data(widget, index) is True
        widget.close()
        widget.deleteLater()

    def test_storage_view_table_row_click_plays_row_select(self, qapp, monkeypatch):
        from src.view.storage_view import StorageView

        ui_filter, calls = self._setup(qapp, monkeypatch)
        view = StorageView()
        view.resize(900, 600)
        view.show()
        qapp.processEvents()
        table = view.get_table_widget()
        for column, value in enumerate(["衣", "牌", "10", "202401001"]):
            table.setItem(0, column, QTableWidgetItem(value))
        qapp.processEvents()

        def _click(row: int, column: int = 0) -> None:
            pos = table.visualRect(table.model().index(row, column)).center()
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            qapp.processEvents()

        _click(0)
        assert calls.count(SoundEffect.ROW_SELECT) == 1
        # 同一行切换列不重复播放
        _click(0, 2)
        assert calls.count(SoundEffect.ROW_SELECT) == 1
        # 点击占位空行不播放
        _click(5)
        assert calls.count(SoundEffect.ROW_SELECT) == 1
        # 切到另一个有数据的新行重新播放
        table.setItem(1, 0, QTableWidgetItem("裤"))
        qapp.processEvents()
        _click(1)
        assert calls.count(SoundEffect.ROW_SELECT) == 2
        qapp.removeEventFilter(ui_filter)
        view.close()
        view.deleteLater()

    def test_table_header_resize_plays_throttled_sound(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        clock = [100.0]
        monkeypatch.setattr(
            "src.utils.audio_ui_filter.time.monotonic", lambda: clock[0]
        )
        table = TableWidget()
        table.setRowCount(2)
        table.setColumnCount(3)
        table.resize(300, 200)
        table.show()
        qapp.processEvents()
        header = table.horizontalHeader()
        header_viewport = header.viewport()
        boundary = header.sectionViewportPosition(0) + header.sectionSize(0)

        def _send(
            event_type: QEvent.Type,
            x: float,
            button: Qt.MouseButton,
            buttons: Qt.MouseButton,
        ) -> None:
            pos = QPointF(x, 5)
            event = QMouseEvent(
                event_type, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier
            )
            ui_filter.eventFilter(header_viewport, event)

        _send(
            QEvent.Type.MouseButtonPress,
            boundary,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        assert calls == [SoundEffect.HEADER_RESIZE]
        # 70ms 内的连续拖动被限频
        clock[0] = 100.03
        _send(
            QEvent.Type.MouseMove,
            boundary + 6,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        assert calls == [SoundEffect.HEADER_RESIZE]
        clock[0] = 100.09
        _send(
            QEvent.Type.MouseMove,
            boundary + 12,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        assert calls == [SoundEffect.HEADER_RESIZE, SoundEffect.HEADER_RESIZE]
        _send(
            QEvent.Type.MouseButtonRelease,
            boundary + 12,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )
        # 松开后的移动不再播放
        clock[0] = 100.30
        _send(
            QEvent.Type.MouseMove,
            boundary + 20,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        assert calls == [SoundEffect.HEADER_RESIZE, SoundEffect.HEADER_RESIZE]
        # 点击表头中间区域（排序/选中）不播放拉伸音效
        clock[0] = 100.50
        _send(
            QEvent.Type.MouseButtonPress,
            50,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        assert calls == [SoundEffect.HEADER_RESIZE, SoundEffect.HEADER_RESIZE]
        qapp.removeEventFilter(ui_filter)
        table.close()
        table.deleteLater()

    def test_table_blank_area_click_does_not_play_row_select(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        table = TableWidget()
        table.setRowCount(2)
        table.setColumnCount(3)
        table.setItem(0, 0, QTableWidgetItem("A"))
        table.resize(240, 400)
        table.show()
        qapp.processEvents()
        blank_pos = QPoint(40, 300)
        assert table.viewport().rect().contains(blank_pos)
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=blank_pos)
        qapp.processEvents()
        assert calls == []
        qapp.removeEventFilter(ui_filter)
        table.close()
        table.deleteLater()

    def test_spinbox_step_button_plays_spin_step(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        spin = SpinBox()
        spin.resize(120, 32)
        buttons = spin.findChildren(QAbstractButton)
        assert buttons
        ui_filter.eventFilter(
            buttons[0], self._mouse_event(QEvent.Type.MouseButtonRelease)
        )
        assert calls[-1] is SoundEffect.SPIN_STEP
        qapp.removeEventFilter(ui_filter)
        spin.deleteLater()

    def test_input_focus_plays_input_focus(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        edit = LineEdit()
        edit.resize(120, 32)
        ui_filter.eventFilter(
            edit,
            QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason),
        )
        assert calls[-1] is SoundEffect.INPUT_FOCUS
        qapp.removeEventFilter(ui_filter)
        edit.deleteLater()

    def test_spinbox_focus_plays_input_focus(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        spin = SpinBox()
        spin.resize(120, 32)
        ui_filter.eventFilter(
            spin,
            QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason),
        )
        assert calls[-1] is SoundEffect.INPUT_FOCUS
        qapp.removeEventFilter(ui_filter)
        spin.deleteLater()

    def test_focus_from_window_activation_is_silent(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        edit = LineEdit()
        edit.resize(120, 32)
        ui_filter.eventFilter(
            edit,
            QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.ActiveWindowFocusReason),
        )
        assert calls == []
        qapp.removeEventFilter(ui_filter)
        edit.deleteLater()

    def test_spin_button_press_suppresses_focus_sound(self, qapp, monkeypatch):
        ui_filter, calls = self._setup(qapp, monkeypatch)
        spin = SpinBox()
        spin.resize(120, 32)
        buttons = spin.findChildren(QAbstractButton)
        assert buttons
        ui_filter.eventFilter(
            buttons[0], self._mouse_event(QEvent.Type.MouseButtonPress)
        )
        before = len(calls)
        ui_filter.eventFilter(
            spin,
            QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.MouseFocusReason),
        )
        assert len(calls) == before
        qapp.removeEventFilter(ui_filter)
        spin.deleteLater()
