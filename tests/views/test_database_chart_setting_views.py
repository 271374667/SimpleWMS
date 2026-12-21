"""DatabaseView、ChartView、SettingView 与 CardFlyoutTableView 测试。"""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QHeaderView, QWidget

from src.component.table_behavior import TableBehavior
from src.config import cfg
from src.view.component_view import card_flyout_table_view as cf
from src.view.chart_view import ChartView
from src.view.component_view.card_flyout_table_view import CardFlyoutTableView
from src.view.database_view import DatabaseView
from src.view.setting_view import SettingView


class TestDatabaseView:
    def test_getters_actions_and_context_menu(self, qapp, monkeypatch):
        view = DatabaseView()
        assert view.get_plugin_select_comboBox() is not None
        assert view.get_table() is not None
        assert view.get_custom_widget() is not None
        assert view.get_description_label() is not None
        assert view.get_submit_button() is not None
        assert view.get_back_button().text() == "返回汇总"
        assert view.get_view_detail_button().text() == "查看明细"
        assert view.get_expand_range_button().text() == "展开区间"
        assert view.get_context_label() is not None
        margins = view.ui.verticalLayout_2.contentsMargins()
        assert (margins.left(), margins.right()) == (16, 16)
        table_margins = view.get_table().layout().contentsMargins()
        assert (table_margins.left(), table_margins.right()) == (0, 0)
        inner_margins = view.get_table()._table.layout().contentsMargins()
        assert (inner_margins.left(), inner_margins.right()) == (0, 0)
        view.set_navigation_state(True, False, "汇总提示")
        assert not view.get_navigation_widget().isHidden()
        assert view.get_back_button().isHidden()
        assert not view.get_view_detail_button().isHidden()
        assert view.get_context_label().text() == "汇总提示"
        view.set_navigation_state(True, True, "A / T恤")
        assert not view.get_back_button().isHidden()
        assert view.get_view_detail_button().isHidden()
        assert not view.get_expand_range_button().isHidden()
        view.set_navigation_state(False, False, "")
        assert view.get_navigation_widget().isHidden()
        assert view.get_refresh_action().text() == "刷新"
        assert view.get_export_action().text() == "导出当前页"
        assert view.get_export_current_page_action().text() == "导出当前页"
        assert view.get_export_all_action().text() == "导出全部筛选结果"
        from PySide6.QtCore import Qt

        assert (
            view.get_table().contextMenuPolicy()
            == Qt.ContextMenuPolicy.CustomContextMenu
        )

        called = []
        view._round_menu = SimpleNamespace(
            exec=lambda *args, **kwargs: called.append((args, kwargs))
        )
        monkeypatch.setattr(
            "src.view.database_view.QCursor.pos", staticmethod(lambda: "pos")
        )
        view._show_menu((0, 0))
        assert called


class TestChartView:
    def test_getters(self, qapp):
        view = ChartView()
        assert view.get_plugin_select_comboBox() is not None
        assert view.get_chart_select_comboBox() is not None
        assert view.get_description_label() is not None
        assert view.get_submit_button() is not None
        assert view.get_web_view() is not None
        spin_box = view.get_max_display_count_spin_box()
        assert spin_box.minimum() == 1
        assert spin_box.maximum() == 50
        assert spin_box.value() == 10
        assert not hasattr(view.ui, "SmoothScrollArea")

    def test_render_mask_syncs_and_reveals_on_ready_title(self, qapp, monkeypatch):
        view = ChartView()
        web_view = view.get_web_view()
        mask = view._render_mask
        assert mask is not None
        assert not mask.isHidden()
        monkeypatch.setattr(view, "_request_frame_ready", lambda: None)
        view.show()
        qapp.processEvents()
        assert mask.geometry() == web_view.rect()
        view._is_waiting_for_frame = True
        view._ready_token = "test-ready"
        view._on_title_changed("test-ready")
        assert mask.isHidden()
        view.close()

    def test_render_mask_shown_again_when_switching_back(self, qapp, monkeypatch):
        view = ChartView()
        mask = view._render_mask
        assert mask is not None
        monkeypatch.setattr(view, "_request_frame_ready", lambda: None)
        view._is_page_loaded = True
        view.show()
        qapp.processEvents()
        assert not mask.isHidden()

        view._is_waiting_for_frame = True
        view._ready_token = "first-ready"
        view._on_title_changed("first-ready")
        assert mask.isHidden()

        # 切到其他页面再切回来时必须重新盖遮罩，避免 WebEngine 恢复显示时闪黑
        view.hide()
        qapp.processEvents()
        view.show()
        qapp.processEvents()
        assert not mask.isHidden()

        view._is_waiting_for_frame = True
        view._ready_token = "second-ready"
        view._on_title_changed("second-ready")
        assert mask.isHidden()
        view.close()

    def test_set_chart_html_shows_mask_while_loading(self, qapp, monkeypatch):
        view = ChartView()
        mask = view._render_mask
        assert mask is not None
        view._reveal_web_view()
        assert mask.isHidden()
        calls: list[str] = []
        monkeypatch.setattr(
            view.get_web_view(), "setHtml", lambda html: calls.append(html)
        )
        view.set_chart_html("<html>chart</html>")
        assert calls == ["<html>chart</html>"]
        assert not mask.isHidden()
        assert view._is_page_loaded is False


class TestSettingView:
    def test_cards_groups_and_scroll_helpers(self, qapp):
        view = SettingView()
        for attr in [
            "general_group",
            "storage_group",
            "backup_path_card",
            "storage_path_card",
            "retrieval_path_card",
            "auto_open_export_folder_card",
            "email_account_card",
            "export_database_card",
            "import_database_card",
            "max_table_rows_card",
            "user_manager_card",
            "log_rotation_days_card",
            "log_retention_days_card",
            "audio_group",
            "audio_device_card",
            "audio_device_combo",
            "voice_enabled_card",
            "sound_enabled_card",
            "sound_volume_card",
            "voice_volume_card",
            "voice_test_card",
            "check_update_card",
        ]:
            assert getattr(view, attr) is not None
        assert not hasattr(view, "statistics_time_basis_card")
        progress = view.get_progress_bar()
        progress.setVal(50)
        assert progress is not None
        expected_icon = QSize(20, 20)
        assert view.log_rotation_days_card.iconLabel.size() == expected_icon
        assert view.voice_enabled_card.iconLabel.size() == expected_icon
        assert view.check_update_card.iconLabel.size() == expected_icon
        view.scroll_to_general_group()
        view.scroll_to_audio_group()
        view.scroll_to_storage_group()
        view.resize(300, 200)

    def test_audio_settings_disabled_keeps_config_values(self, qapp):
        cfg.set(cfg.sound_enabled, True)
        cfg.set(cfg.voice_enabled, True)
        view = SettingView()
        view.set_audio_settings_enabled(False)
        for card in (
            view.audio_device_card,
            view.voice_enabled_card,
            view.sound_enabled_card,
            view.sound_volume_card,
            view.voice_volume_card,
            view.voice_test_card,
        ):
            assert card.isEnabled() is False
        assert cfg.get(cfg.sound_enabled) is True
        assert cfg.get(cfg.voice_enabled) is True
        assert view.voice_enabled_card.isChecked() is True
        assert view.sound_enabled_card.isChecked() is True

    def test_audio_output_device_combo(self, qapp):
        view = SettingView()
        assert view.audio_device_combo.count() == 1
        assert view.audio_device_combo.currentData() == ""
        assert view.get_audio_output_device() == ""
        view.set_audio_output_devices([("dev-1", "扬声器 (USB)"), ("dev-2", "耳机")])
        assert view.audio_device_combo.count() == 3
        assert view.audio_device_combo.currentData() == ""
        view.set_audio_output_device("dev-2")
        assert view.get_audio_output_device() == "dev-2"
        view.set_audio_output_device("missing")
        assert view.get_audio_output_device() == ""


class TestCardFlyoutTableView:
    def test_setters_get_view_and_show_flyout(self, qapp, monkeypatch):
        window = QWidget()
        window.resize(400, 300)
        target = QWidget(window)
        flyout = CardFlyoutTableView(window, target)
        flyout.set_title("标题")
        flyout.set_content("内容")
        flyout.set_is_closeable(False)
        assert flyout.get_table() is not None
        flyout.get_table().setColumnCount(2)
        header = flyout.get_table().horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert header.stretchLastSection() is False
        assert header.minimumSectionSize() == TableBehavior.MIN_SECTION_WIDTH
        view = flyout.get_view()
        assert view is flyout.flyout_view
        assert flyout.title == "标题"
        assert flyout.content == "内容"
        assert flyout.is_closeable is False

        closed = []
        flyout_closed_events = []

        class FakeSignal:
            def __init__(self) -> None:
                self._slots = []

            def connect(self, slot) -> None:
                self._slots.append(slot)

            def emit(self, *args) -> None:
                for slot in list(self._slots):
                    slot(*args)

        destroyed = FakeSignal()
        fake_window = SimpleNamespace(
            close=lambda: closed.append(True), destroyed=destroyed
        )
        calls = []

        class FakeTeachingTip:
            @staticmethod
            def make(**kwargs):
                calls.append(kwargs)
                return fake_window

        monkeypatch.setattr(cf, "TeachingTip", FakeTeachingTip)
        flyout.flyout_closed.connect(lambda: flyout_closed_events.append(True))
        flyout.show_flyout()
        assert calls
        assert calls[0]["duration"] == 30000
        assert calls[0]["target"] is target
        flyout.flyout_view.closed.emit()
        assert closed == [True]
        assert flyout_closed_events == [True]

    def test_flyout_timeout_destroy_notifies_closed(self, qapp, monkeypatch):
        window = QWidget()
        target = QWidget(window)
        flyout = CardFlyoutTableView(window, target)
        closed = []
        flyout_closed_events = []

        class FakeSignal:
            def __init__(self) -> None:
                self._slots = []

            def connect(self, slot) -> None:
                self._slots.append(slot)

            def emit(self, *args) -> None:
                for slot in list(self._slots):
                    slot(*args)

        destroyed = FakeSignal()
        fake_window = SimpleNamespace(
            close=lambda: closed.append(True), destroyed=destroyed
        )

        class FakeTeachingTip:
            @staticmethod
            def make(**kwargs):
                return fake_window

        monkeypatch.setattr(cf, "TeachingTip", FakeTeachingTip)
        flyout.flyout_closed.connect(lambda: flyout_closed_events.append(True))
        flyout.show_flyout()
        destroyed.emit(fake_window)
        assert flyout_closed_events == [True]
        assert closed == []

    def test_demo_window_click_creates_flyout(self, qapp, monkeypatch):
        demo_module = cf
        shown = []
        monkeypatch.setattr(
            demo_module.CardFlyoutTableView,
            "show_flyout",
            lambda self: shown.append(self),
        )
        window = demo_module.MyWindow()
        window.e_clicked()
        assert len(shown) == 1
        assert shown[0].table.rowCount() == 20
        assert shown[0].table.columnCount() == 4
