"""DatabasePresenter 测试：插件切换、分级下钻、分页、刷新与表格导出。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.core.wms_dataclass import (
    BasicSearchDataclass,
    InventoryBatchSummaryDataclass,
    InventoryWaveSummaryDataclass,
    InventorySummaryDataclass,
)
from src.presenter import database_presenter as dp
from src.presenter.database_presenter import DatabasePresenter
from tests.presenters.helpers import (
    AudioRecorder,
    FakeRunningThread,
    ImmediateQThreadWithReturn,
    MessageRecorder,
)


@pytest.fixture
def database_presenter(qapp, monkeypatch):
    monkeypatch.setattr(dp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = DatabasePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


@pytest.fixture
def seeded_search_data(batch_factory, inventory_factory):
    from datetime import datetime, timedelta

    old_batch = batch_factory(
        "202401001", created_time=datetime.now() - timedelta(days=5)
    )
    today_batch = batch_factory("202401002", created_time=datetime.now())
    inv1 = inventory_factory(
        item_name="衣",
        brand="牌",
        price=10.0,
        batch=old_batch,
        is_sold=0,
        return_times=0,
    )
    inv2 = inventory_factory(
        item_name="裤",
        brand="牌",
        price=20.0,
        batch=today_batch,
        is_sold=1,
        return_times=2,
    )
    inv3 = inventory_factory(
        item_name="帽",
        brand="牌",
        price=30.0,
        batch=today_batch,
        is_sold=0,
        return_times=1,
    )
    return inv1, inv2, inv3


def _select_plugin(combo, name: str) -> None:
    combo.setCurrentIndex(combo.findText(name))


class TestDatabasePresenterInitAndPlugins:
    def test_init_plugins_table_and_controls(self, database_presenter):
        presenter, _ = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        assert [combo.itemText(i) for i in range(combo.count())] == [
            "库存汇总",
            "基础搜索",
            "滞销商品",
            "脱销商品",
            "查看退货",
        ]
        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")
        assert view.get_description_label().text() == plugin.get_description()
        layout = view.get_custom_widget().layout()
        assert layout is not None and layout.count() >= 1
        table = view.get_table()
        assert table.get_data() == []
        assert view.get_page_info_label().text() == "共 0 条，第 1/1 页"
        assert table.get_table().model().columnCount() == len(
            InventorySummaryDataclass.__dataclass_fields__
        )
        assert not view.get_navigation_widget().isHidden()
        assert view.get_back_button().isHidden()
        assert not view.get_view_detail_button().isHidden()

    def test_switch_plugins_updates_description_widgets_and_table(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        table = view.get_table()
        assert table.get_data() == []
        expected_counts = {
            "基础搜索": 3,
            "滞销商品": 1,
            "脱销商品": 1,
            "查看退货": 2,
            "库存汇总": 3,
        }
        for name, expected_count in expected_counts.items():
            _select_plugin(combo, name)
            plugin = presenter._database_plugin_manager.get_plugin_by_name(
                combo.currentText()
            )
            assert view.get_description_label().text() == plugin.get_description()
            assert len(table.get_data()) == expected_count
            assert view.get_page_info_label().text() == (
                f"共 {expected_count} 条，第 1/1 页"
            )
            assert table._pagination.isHidden()
        # 基础搜索保持原样且隐藏分级导航栏
        _select_plugin(combo, "基础搜索")
        assert view.get_navigation_widget().isHidden()

    def test_plugin_changed_invalid_plugin_shows_error(
        self, database_presenter, monkeypatch
    ):
        presenter, rec = database_presenter
        monkeypatch.setattr(
            presenter._database_plugin_manager, "get_plugin_by_name", lambda name: None
        )
        presenter._plugin_changed()
        assert rec.has_infobar("error", "插件初始化失败")

    def test_switch_plugin_resets_page_and_connects_signal_once(
        self, database_presenter, monkeypatch
    ):
        presenter, _ = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        table = view.get_table()
        _select_plugin(combo, "基础搜索")
        base_plugin = presenter._database_plugin_manager.get_plugin_by_name("基础搜索")
        assert base_plugin is not None
        base_plugin.set_current_page(3)
        # 切换到其他插件后再切回，基础搜索页码应被重置为 1
        _select_plugin(combo, "库存汇总")
        _select_plugin(combo, "基础搜索")
        assert type(base_plugin).current_page == 1
        assert table._pagination.get_current_page() == 1
        # 来回切换多次后，分页信号只应触发一次 _submit
        calls = []
        monkeypatch.setattr(presenter, "_submit", lambda: calls.append(1))
        table.get_pagination_current_page_signal().emit(1)
        assert len(calls) == 1

    def test_init_plugins_empty_and_invalid_plugin_errors(
        self, database_presenter, monkeypatch
    ):
        presenter, rec = database_presenter
        manager = presenter._database_plugin_manager
        monkeypatch.setattr(manager, "get_all_plugins", lambda: {})
        presenter._init_plugins()
        assert rec.has_infobar(
            "error", "插件初始化失败", "插件初始化失败,没有获取到任何插件"
        )

        plugin = manager.get_plugin_by_name("库存汇总")
        monkeypatch.setattr(manager, "get_all_plugins", lambda: {"库存汇总": plugin})
        monkeypatch.setattr(manager, "get_plugin_by_name", lambda name: None)
        presenter._init_plugins()
        assert rec.has_infobar("error", "插件初始化失败")

    def test_get_current_plugin_invalid_text_returns_none(self, database_presenter):
        presenter, _ = database_presenter
        fake_combo = SimpleNamespace(currentText=lambda: "不存在")
        assert presenter._get_current_plugin(fake_combo) is None

    def test_submit_with_no_plugin_shows_error(self, database_presenter, monkeypatch):
        presenter, rec = database_presenter
        monkeypatch.setattr(
            presenter._database_plugin_manager, "get_plugin_by_name", lambda name: None
        )
        presenter._submit()
        assert rec.has_infobar("error", "插件初始化失败")

    def test_cell_edit_rejected_plays_error_sound(
        self, database_presenter, seeded_search_data, monkeypatch
    ):
        from src.common.audio.sound_effect import SoundEffect

        effects: list[SoundEffect] = []
        recorder = SimpleNamespace(play_effect=effects.append)
        monkeypatch.setattr(
            "src.utils.audio_service.AudioService.instance",
            classmethod(lambda cls: recorder),
        )
        presenter, _ = database_presenter
        view = presenter.get_view()
        view.get_submit_button().click()
        model = view.get_table().get_table().model()
        index = model.index(0, 0)
        original_text = model.data(index)
        assert model.setData(index, "被修改的值") is False
        assert model.data(index) == original_text
        assert effects == [SoundEffect.ERROR]


class TestDatabasePresenterQueryAndExport:
    def test_submit_all_plugins(self, database_presenter, seeded_search_data):
        presenter, _ = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        table = view.get_table()
        for index in range(5):
            combo.setCurrentIndex(index)
            view.get_submit_button().click()
            assert len(table.get_data()) > 0, f"插件索引 {index} 没有查询结果"
        # 切回基础搜索为分页测试做准备
        _select_plugin(combo, "基础搜索")
        view.get_submit_button().click()
        assert len(table.get_data()) == 3

    def test_deep_pagination_over_offset_limit_is_blocked(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        _select_plugin(combo, "基础搜索")
        plugin = presenter._database_plugin_manager.get_plugin_by_name("基础搜索")
        plugin.per_page_count = 50
        plugin.set_current_page(1)
        presenter._on_pagination_changed(2002)
        assert rec.has_infobar("warning", "已限制深分页")
        assert plugin.current_page == 1

    def test_pagination_and_signal_reconnect(
        self, database_presenter, seeded_search_data
    ):
        presenter, _ = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        _select_plugin(combo, "基础搜索")
        plugin = presenter._database_plugin_manager.get_plugin_by_name("基础搜索")
        plugin.per_page_count = 2
        view.get_submit_button().click()
        table = view.get_table()
        assert len(table.get_data()) == 2
        assert table._pagination.get_total_pages() == 2
        assert not table._pagination.isHidden()
        assert view.get_page_info_label().text() == "共 3 条，第 1/2 页"

        # 分页信号 → 插件 set_current_page + presenter._submit
        table.get_pagination_current_page_signal().emit(2)
        assert type(plugin).current_page == 2
        assert len(table.get_data()) == 1
        assert table.get_data()[0].商品名称 == "帽"
        assert view.get_page_info_label().text() == "共 3 条，第 2/2 页"

    def test_auto_query_on_init_reads_existing_data(
        self, qapp, monkeypatch, batch_factory, inventory_factory
    ):
        batch = batch_factory("202401001")
        inventory_factory(item_name="启动查询衣", brand="牌", price=10.0, batch=batch)
        monkeypatch.setattr(dp, "QThreadWithReturn", ImmediateQThreadWithReturn)
        presenter = DatabasePresenter()
        view = presenter.get_view()
        assert [row.产品名称 for row in view.get_table().get_data()] == ["启动查询衣"]
        assert view.get_page_info_label().text() == "共 1 条，第 1/1 页"

    def test_pagination_invalid_input_shows_visible_warning(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        _select_plugin(view.get_plugin_select_comboBox(), "基础搜索")
        plugin = presenter._database_plugin_manager.get_plugin_by_name("基础搜索")
        plugin.per_page_count = 2
        view.get_submit_button().click()
        pagination = view.get_table()._pagination
        pagination.lineEdit.setText("99")
        pagination._on_line_edit_return_pressed()
        assert rec.has_infobar("warning", "页码输入错误", "输入的页码超出范围")
        pagination.lineEdit.setText("abc")
        pagination._on_line_edit_return_pressed()
        assert rec.has_infobar("warning", "页码输入错误", "输入的页码不是数字")

    def test_reset_filter_resets_page_and_queries(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        _select_plugin(view.get_plugin_select_comboBox(), "基础搜索")
        plugin = presenter._database_plugin_manager.get_plugin_by_name("基础搜索")
        plugin.per_page_count = 2
        view.get_submit_button().click()
        view.get_table().get_pagination_current_page_signal().emit(2)
        assert type(plugin).current_page == 2

        # 重置筛选项后回到第一页、清空排序并自动查询
        from PySide6.QtCore import Qt

        view.get_table().get_table().sortByColumn(0, Qt.SortOrder.AscendingOrder)
        assert view.get_table()._table.get_sort_column_value() is not None
        widget = plugin.custom_widget
        widget.get_retype_btn().click()
        assert type(plugin).current_page == 1
        assert view.get_table()._pagination.get_current_page() == 1
        assert view.get_table()._table.get_sort_column_value() is None
        assert len(view.get_table().get_data()) == 2
        assert view.get_page_info_label().text() == "共 3 条，第 1/2 页"

    def test_plugin_switch_and_refresh_reset_sort_state(
        self, database_presenter, seeded_search_data
    ):
        from PySide6.QtCore import Qt

        presenter, _ = database_presenter
        view = presenter.get_view()
        combo = view.get_plugin_select_comboBox()
        _select_plugin(combo, "基础搜索")
        table = view.get_table()
        view.get_submit_button().click()
        table.get_table().sortByColumn(1, Qt.SortOrder.AscendingOrder)
        assert table._table.get_sort_column_value() == (
            "商品名称",
            Qt.SortOrder.AscendingOrder,
        )
        view.get_refresh_action().trigger()
        # 刷新只重新查询，不清除当前排序状态
        assert table._table.get_sort_column_value() is not None
        _select_plugin(combo, "库存汇总")
        assert table._table.get_sort_column_value() is None

    def test_refresh_action_refreshes_data(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        view.get_refresh_action().trigger()
        assert rec.has_infobar("success", "刷新成功", "所有的数据已经重新从数据库获取")
        assert len(view.get_table().get_data()) == 3

    def test_export_action_cancel_and_success(
        self, database_presenter, seeded_search_data, tmp_path: Path, monkeypatch
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        _select_plugin(view.get_plugin_select_comboBox(), "基础搜索")
        view.get_refresh_action().trigger()
        table_data = view.get_table().get_data()
        assert len(table_data) == 3

        class FakeDialog:
            result = ("", "")

            @staticmethod
            def getSaveFileName(*args, **kwargs):
                return FakeDialog.result

        monkeypatch.setattr(dp, "QFileDialog", FakeDialog)
        # 清空查询阶段的加载提示记录，再验证取消导出不新增状态提示
        rec.state_tooltips.clear()
        rec.finish_tooltips.clear()
        # 取消导出
        view.get_export_action().trigger()
        assert rec.state_tooltips == []

        target = tmp_path / "table_export.xlsx"
        FakeDialog.result = (str(target), "Excel Files (*.xlsx)")
        view.get_export_action().trigger()
        assert target.exists()
        rows = list(openpyxl.load_workbook(target).active.iter_rows(values_only=True))
        assert rows[0] == tuple(BasicSearchDataclass.__annotations__.keys())
        assert len(rows) == 4
        assert rec.state_tooltips and rec.finish_tooltips
        assert rec.finish_tooltips[-1][0] == "成功"
        assert rec.finish_tooltips[-1][1] == f"数据已经成功导出到{target}"

    def test_export_summary_and_detail_use_current_level_dataclass(
        self, database_presenter, seeded_search_data, tmp_path: Path, monkeypatch
    ):
        presenter, _ = database_presenter
        view = presenter.get_view()
        view.get_submit_button().click()

        class FakeDialog:
            result = ("", "")

            @staticmethod
            def getSaveFileName(*args, **kwargs):
                return FakeDialog.result

        monkeypatch.setattr(dp, "QFileDialog", FakeDialog)

        summary_target = tmp_path / "summary.xlsx"
        FakeDialog.result = (str(summary_target), "Excel Files (*.xlsx)")
        view.get_export_all_action().trigger()
        summary_rows = list(
            openpyxl.load_workbook(summary_target).active.iter_rows(values_only=True)
        )
        assert summary_rows[0] == tuple(
            InventorySummaryDataclass.__dataclass_fields__.keys()
        )
        assert len(summary_rows) == 4

        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")
        assert plugin.enter_group(view.get_table().get_data()[0]) is True
        presenter._refresh_after_view_state_change()
        detail_target = tmp_path / "detail.xlsx"
        FakeDialog.result = (str(detail_target), "Excel Files (*.xlsx)")
        view.get_export_all_action().trigger()
        detail_rows = list(
            openpyxl.load_workbook(detail_target).active.iter_rows(values_only=True)
        )
        assert detail_rows[0] == tuple(
            InventoryBatchSummaryDataclass.__dataclass_fields__.keys()
        )
        assert len(detail_rows) == 2

    def test_export_action_voice_and_effect(
        self,
        database_presenter,
        seeded_search_data,
        tmp_path: Path,
        monkeypatch,
    ):
        audio = AudioRecorder()
        monkeypatch.setattr(
            "src.utils.audio_service.AudioService.instance",
            classmethod(lambda cls: audio),
        )
        presenter, _ = database_presenter
        view = presenter.get_view()
        _select_plugin(view.get_plugin_select_comboBox(), "基础搜索")
        view.get_refresh_action().trigger()

        class FakeDialog:
            result = ("", "")

            @staticmethod
            def getSaveFileName(*args, **kwargs):
                return FakeDialog.result

        monkeypatch.setattr(dp, "QFileDialog", FakeDialog)

        # 取消导出不播报
        view.get_export_action().trigger()
        assert audio.spoken == []
        assert audio.effects == []

        target = tmp_path / "voice_export.xlsx"
        FakeDialog.result = (str(target), "Excel Files (*.xlsx)")
        view.get_export_action().trigger()
        assert target.exists()
        assert audio.effects[-1] is SoundEffect.SUCCESS
        assert audio.spoken == [
            SpeechText.SYS_EXPORT_START,
            SpeechText.SYS_EXPORT_SUCCESS,
        ]

        audio.effects.clear()
        audio.spoken.clear()

        def fail_export(_path):
            raise RuntimeError("磁盘已满")

        monkeypatch.setattr(presenter._excel_handler, "export2excel", fail_export)
        view.get_export_action().trigger()
        assert audio.effects[-1] is SoundEffect.ERROR
        assert audio.spoken == [
            SpeechText.SYS_EXPORT_START,
            SpeechText.SYS_EXPORT_FAIL,
        ]

    def test_export_all_filtered_results_exports_every_matching_row(
        self,
        database_presenter,
        seeded_search_data,
        tmp_path: Path,
        monkeypatch,
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        _select_plugin(view.get_plugin_select_comboBox(), "基础搜索")
        plugin = presenter._database_plugin_manager.get_plugin_by_name("基础搜索")
        plugin.per_page_count = 2
        view.get_submit_button().click()
        assert len(view.get_table().get_data()) == 2

        class FakeDialog:
            result = ("", "")

            @staticmethod
            def getSaveFileName(*args, **kwargs):
                return FakeDialog.result

        monkeypatch.setattr(dp, "QFileDialog", FakeDialog)
        target = tmp_path / "all_filtered.xlsx"
        FakeDialog.result = (str(target), "Excel Files (*.xlsx)")
        rec.state_tooltips.clear()
        rec.finish_tooltips.clear()
        view.get_export_all_action().trigger()
        assert target.exists()
        rows = list(openpyxl.load_workbook(target).active.iter_rows(values_only=True))
        assert rows[0] == tuple(BasicSearchDataclass.__annotations__.keys())
        assert len(rows) == 4
        assert rec.state_tooltips[-1] == (
            "正在导出全部筛选结果...",
            f"正在查询并导出到{target}",
        )
        assert rec.finish_tooltips[-1][0] == "成功"
        assert f"已导出 3 条全部筛选结果到{target}" in rec.finish_tooltips[-1][1]

    def test_export_all_filtered_results_failure_shows_error_dialog(
        self,
        database_presenter,
        seeded_search_data,
        tmp_path: Path,
        monkeypatch,
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()

        class FakeDialog:
            result = (str(tmp_path / "all_fail.xlsx"), "Excel Files (*.xlsx)")

            @staticmethod
            def getSaveFileName(*args, **kwargs):
                return FakeDialog.result

        def fail_export(_handler, _path):
            raise RuntimeError("磁盘已满")

        monkeypatch.setattr(dp, "QFileDialog", FakeDialog)
        monkeypatch.setattr(dp.ExcelHandler, "export2excel", fail_export)
        rec.error_dialogs.clear()
        view.get_export_all_action().trigger()
        assert rec.error_dialogs[-1][0] == "导出失败"
        assert "全部筛选结果没有导出到文件" in rec.error_dialogs[-1][1]
        assert "磁盘已满" in rec.error_dialogs[-1][1]
        assert not FakeDialog.result[0] or not Path(FakeDialog.result[0]).exists()
        assert rec.finish_tooltips

    def test_export_all_cancel_does_not_start_export(
        self, database_presenter, seeded_search_data, tmp_path: Path, monkeypatch
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()

        class FakeDialog:
            @staticmethod
            def getSaveFileName(*args, **kwargs):
                return ("", "")

        monkeypatch.setattr(dp, "QFileDialog", FakeDialog)
        rec.state_tooltips.clear()
        rec.finish_tooltips.clear()
        view.get_export_all_action().trigger()
        assert rec.state_tooltips == []
        assert rec.finish_tooltips == []

    def test_getters(self, database_presenter):
        presenter, _ = database_presenter
        assert presenter.get_view() is not None
        assert presenter.get_model() is not None

    def test_submit_shows_loading_state_and_finishes(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        presenter._submit()
        assert rec.state_tooltips[-1] == ("正在查询数据...", "请稍候...")
        assert rec.finish_tooltips
        assert len(presenter.get_view().get_table().get_data()) == 3

    def test_submit_failure_shows_error_dialog_and_finishes_state(
        self, database_presenter, monkeypatch
    ):
        presenter, rec = database_presenter
        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")

        def failing_task():
            def run():
                raise RuntimeError("数据库已锁定")

            return run

        monkeypatch.setattr(
            plugin, "create_query_task", lambda **kwargs: failing_task()
        )
        presenter._submit()
        assert rec.state_tooltips[-1] == ("正在查询数据...", "请稍候...")
        assert rec.finish_tooltips
        assert rec.error_dialogs
        assert rec.error_dialogs[-1][0] == "查询失败"
        assert "数据库已锁定" in rec.error_dialogs[-1][1]
        assert not rec.has_infobar("success", "刷新成功")

    def test_submit_ignored_while_background_task_running(
        self, database_presenter, monkeypatch
    ):
        presenter, _ = database_presenter
        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")
        called: list[bool] = []
        monkeypatch.setattr(
            plugin,
            "create_query_task",
            lambda **kwargs: called.append(True) or (lambda: None),
        )
        monkeypatch.setattr(presenter, "has_running_background_tasks", lambda: True)
        presenter._submit()
        assert called == []

    def test_background_thread_status_and_shutdown(self, database_presenter):
        presenter, _ = database_presenter
        fake_thread = FakeRunningThread()
        presenter._query_thread = fake_thread  # type: ignore[assignment]
        assert presenter.has_running_background_tasks() is True
        presenter.shutdown_background_tasks()
        assert fake_thread.cancelled is True
        assert fake_thread.force_stop is True


class TestDatabasePresenterHierarchy:
    def test_drill_down_and_back_resets_page_and_table(
        self, database_presenter, seeded_search_data
    ):
        presenter, _ = database_presenter
        view = presenter.get_view()
        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")
        plugin.per_page_count = 1
        view.get_submit_button().click()
        summary_row = view.get_table().get_data()[0]
        assert presenter._handle_row_activation(summary_row) is None
        assert plugin.is_detail_level() is True
        assert plugin.current_level == 2
        assert plugin.current_page == 1
        assert view.get_table().get_table().model().columnCount() == len(
            InventoryBatchSummaryDataclass.__dataclass_fields__
        )
        assert len(view.get_table().get_data()) == 1
        assert view.get_context_label().text().startswith("牌 / ")
        assert not view.get_back_button().isHidden()
        assert view.get_view_detail_button().isHidden()
        assert not view.get_expand_range_button().isHidden()

        view.get_back_button().click()
        assert plugin.current_level == 1
        assert view.get_table().get_table().model().columnCount() == len(
            InventorySummaryDataclass.__dataclass_fields__
        )
        assert len(view.get_table().get_data()) == 1
        assert view.get_back_button().isHidden()
        assert not view.get_view_detail_button().isHidden()

    def test_view_detail_button_enters_group_or_warns_without_selection(
        self, database_presenter, seeded_search_data
    ):
        presenter, rec = database_presenter
        view = presenter.get_view()
        view.get_submit_button().click()
        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")
        view.get_table().get_table().setCurrentIndex(
            view.get_table().get_table().model().index(999, 0)
        )
        view.get_view_detail_button().click()
        assert rec.has_infobar("warning", "未选择行")

        view.get_table().get_table().setCurrentIndex(
            view.get_table().get_table().model().index(0, 0)
        )
        view.get_view_detail_button().click()
        assert plugin.is_detail_level() is True
        view.get_expand_range_button().click()
        assert rec.has_infobar("warning", "未选择行")

    def test_dimension_toggle_in_detail_switches_table_dataclass(
        self, database_presenter, seeded_search_data
    ):
        presenter, _ = database_presenter
        view = presenter.get_view()
        view.get_submit_button().click()
        plugin = presenter._database_plugin_manager.get_plugin_by_name("库存汇总")
        presenter._handle_row_activation(view.get_table().get_data()[0])
        assert plugin.is_detail_level() is True
        assert view.get_table().get_table().model().columnCount() == len(
            InventoryBatchSummaryDataclass.__dataclass_fields__
        )
        plugin.custom_widget.get_mode_combo().setCurrentIndex(1)
        assert plugin.is_detail_level() is True
        assert view.get_table().get_table().model().columnCount() == len(
            InventoryWaveSummaryDataclass.__dataclass_fields__
        )
        assert len(view.get_table().get_data()) >= 1

    def test_range_activation_opens_dialog(
        self, database_presenter, seeded_search_data, monkeypatch
    ):
        presenter, _ = database_presenter
        view = presenter.get_view()
        view.get_submit_button().click()
        calls: list[object] = []

        class FakeDialog:
            def __init__(self, selection, factory, per_page_count, parent=None):
                calls.append(("init", selection, factory, per_page_count, parent))

            def exec(self):
                calls.append(("exec",))
                return 0

        monkeypatch.setattr(dp, "Ean13RangeDialog", FakeDialog)
        presenter._handle_row_activation(view.get_table().get_data()[0])
        detail_row = view.get_table().get_data()[0]
        presenter._handle_row_activation(detail_row)
        assert calls[0][0] == "init"
        selection = calls[0][1]
        assert selection.count >= 1
        assert selection.start_ean13 == selection.end_ean13
        assert calls[0][3] == presenter._database_plugin_manager.get_plugin_by_name(
            "库存汇总"
        ).per_page_count
        assert calls[1] == ("exec",)
        presenter._handle_row_activation(detail_row)
        assert calls[-1] == ("exec",)
